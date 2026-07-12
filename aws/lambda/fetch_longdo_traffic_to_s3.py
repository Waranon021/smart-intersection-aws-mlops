"""AWS Lambda ingestion function for collecting Longdo traffic-speed observations.

Presentation role
-----------------
This file represents the cloud data-ingestion entry point. EventBridge invokes the Lambda
function on a schedule, the function calls the Longdo Traffic API for three case-study points,
and each response is stored as partitioned raw JSON in Amazon S3. The output becomes the input
for src/processing/process_longdo_raw_to_csv.py after the S3 data is downloaded locally.

Important boundaries
--------------------
The function collects road-speed observations and source metadata; it does not control SUMO or
real traffic signals. API keys and bucket names are read from Lambda environment variables so
credentials remain outside source code. Inline comments beside constants and processing steps are
written as presentation notes explaining why each field exists and how it connects to the pipeline.
"""

import json                                                                 # JSON library for converting Python dictionaries into JSON text and parsing Longdo API responses.
import os                                                                   # OS library for reading AWS Lambda environment variables such as API key and S3 bucket name.
import urllib.parse                                                         # URL parsing library for safely converting API parameters into query-string format.
import urllib.request                                                       # Built-in HTTP request library for calling Longdo API without installing external packages.
from datetime import datetime, timezone, timedelta                          # Datetime tools for generating Bangkok timestamps and S3 partition paths.

import boto3                                                                # AWS SDK for Python used by Lambda to write JSON objects into Amazon S3.


s3             = boto3.client("s3")                                          # S3 client created once outside handler for connection reuse across Lambda invocations.
BANGKOK_TZ     = timezone(timedelta(hours=7))                                # Bangkok timezone defined as UTC+7 for local collection timestamp and S3 folder partitioning.


POINTS         = [                                                           # Static traffic sampling points for the Makkasan / Asok-Din Daeng case study.
    {
        "id":       "makkasan_crossing_reference",                           # Unique identifier for the main railway-crossing reference point.
        "name":     "Asok-Din Daeng / Makkasan railway crossing reference point",    # Human-readable point name for report and dashboard interpretation.
        "lon":      100.56376308626463,                                      # Longitude of the main case-study reference point from Google Maps.
        "lat":      13.75029526515075,                                       # Latitude of the main case-study reference point from Google Maps.
        "purpose":  "case_reference",                                        # Point purpose indicating the main incident and case-study location.
    },
    {
        "id":       "asok_din_daeng_west_approach",                          # Unique identifier for the west-side approach sampling point.
        "name":     "Asok-Din Daeng west approach before railway crossing",  # Human-readable point name describing the approach before the crossing area.
        "lon":      100.56330,                                               # Longitude used for Longdo traffic-speed sampling near the west approach.
        "lat":      13.75020,                                                # Latitude used for Longdo traffic-speed sampling near the west approach.
        "purpose":  "traffic_speed_sampling",                                # Point purpose indicating traffic-speed collection rather than map reference only.
    },
    {
        "id":       "asok_din_daeng_east_approach",                          # Unique identifier for the east-side approach sampling point.
        "name":     "Asok-Din Daeng east approach after railway crossing",   # Human-readable point name describing the approach after the crossing area.
        "lon":      100.56410,                                               # Longitude used for Longdo traffic-speed sampling near the east approach.
        "lat":      13.75035,                                                # Latitude used for Longdo traffic-speed sampling near the east approach.
        "purpose":  "traffic_speed_sampling",                                # Point purpose indicating traffic-speed collection for surrounding road context.
    },
]


def fetch_longdo_traffic_speed(api_key: str, point: dict, longdo_range: str) -> dict:
    # Longdo Traffic Speed API caller.
    # Main purpose: request traffic speed for one sampling point and return a structured point-level result.
    # Pipeline position: this function is called once per point inside each scheduled Lambda execution.

    base_url       = "https://api.longdo.com/RouteService/json/traffic/speed"   # Longdo Traffic Speed API endpoint used for road-level traffic-speed lookup.

    params         = {                                                          # Query parameters sent to Longdo API.
        "lon":     point["lon"],                                                # Longitude of the target sampling point.
        "lat":     point["lat"],                                                # Latitude of the target sampling point.
        "range":   longdo_range,                                                # Search radius in degrees for snapping point to nearby road segment.
        "locale":  "th",                                                        # Thai locale selected to keep Thai road names in API response.
        "key":     api_key,                                                     # Longdo API key read from Lambda environment variable.
    }

    url            = base_url + "?" + urllib.parse.urlencode(params)            # Full request URL created by safely encoding query parameters.

    with urllib.request.urlopen(url, timeout=20) as response:                   # HTTP GET request sent to Longdo API with timeout protection.
        status_code = response.status                                           # HTTP status code captured for data-quality checking.
        body        = response.read().decode("utf-8")                           # Response body decoded from bytes into UTF-8 text.

    try:                                                                        # JSON parsing attempted for normal Longdo responses.
        data       = json.loads(body)                                           # API response converted from JSON text into Python dictionary.
    except json.JSONDecodeError:                                                # Fallback branch for unexpected non-JSON response.
        data       = {"raw_text": body}                                         # Raw response text preserved for debugging and audit trail.

    return {                                                                    # Structured point-level result returned to the main Lambda handler.
        "point_id":     point["id"],                                            # Sampling point identifier copied from POINTS configuration.
        "point_name":   point["name"],                                          # Sampling point name copied for readability in processed data.
        "purpose":      point["purpose"],                                       # Sampling point purpose copied for later filtering and interpretation.
        "request_lon":  point["lon"],                                           # Requested longitude retained for traceability.
        "request_lat":  point["lat"],                                           # Requested latitude retained for traceability.
        "status_code":  status_code,                                            # Longdo HTTP response status retained for data-quality checks.
        "response":     data,                                                   # Parsed Longdo API response stored as nested raw payload.
    }


def lambda_handler(event, context):
    # AWS Lambda entry point.
    # Main purpose: collect traffic speed from all configured points and store one raw JSON file into Amazon S3.
    # Trigger source: Amazon EventBridge Scheduler runs this handler every 10 minutes during the data-collection period.

    api_key        = os.environ["LONGDO_API_KEY"]                               # Longdo API key loaded from AWS Lambda environment variables.

    bucket         = os.environ["S3_BUCKET"]                                    # Target S3 bucket name loaded from AWS Lambda environment variables.

    longdo_range   = os.environ.get("LONGDO_RANGE", "0.001")                    # Longdo search radius loaded from environment variable with default fallback.

    now_bkk        = datetime.now(BANGKOK_TZ)                                   # Current Bangkok time generated for timestamp and S3 partition path.

    results        = []                                                         # List for storing point-level API results from this Lambda run.

    for point in POINTS:                                                        # Iterates through each configured traffic sampling point.
        try:                                                                    # Error handling keeps one failed point from stopping the whole Lambda run.
            result = fetch_longdo_traffic_speed(api_key, point, longdo_range)   # Longdo API called for one sampling point.
        except Exception as error:                                              # Any point-level error captured as structured data.
            result = {                                                          # Error record created in the same point-level structure.
                "point_id":     point["id"],                                    # Sampling point identifier retained even when API call fails.
                "point_name":   point["name"],                                  # Sampling point name retained for debugging.
                "purpose":      point["purpose"],                               # Sampling point purpose retained for interpretation.
                "request_lon":  point["lon"],                                   # Requested longitude retained for audit trail.
                "request_lat":  point["lat"],                                   # Requested latitude retained for audit trail.
                "status_code":  None,                                           # Status code set to None when HTTP response is unavailable.
                "error":        str(error),                                     # Error message stored for CloudWatch and data-quality analysis.
            }

        results.append(result)                                                  # Point-level result appended to current Lambda collection batch.

    record         = {                                                          # Raw data record prepared for S3 storage.
        "collected_at_bangkok": now_bkk.isoformat(timespec="seconds"),          # Collection timestamp stored in Bangkok local time.
        "source":                "longdo_traffic_speed",                        # Source label identifying the upstream API.
        "case_study":            "Asok-Din Daeng / Makkasan railway crossing area",    # Case study label stored inside every raw file.
        "point_count":           len(POINTS),                                   # Number of configured points stored for validation.
        "results":               results,                                       # Complete point-level results stored as nested raw payload.
    }

    key            = (                                                          # S3 object key created with partition-style folder structure.
        "raw/longdo_traffic_speed/"                                             # Raw-zone prefix for Longdo traffic-speed data.
        f"year={now_bkk.year}/"                                                 # Year partition generated from Bangkok timestamp.
        f"month={now_bkk.month:02d}/"                                           # Month partition generated with two-digit formatting.
        f"day={now_bkk.day:02d}/"                                               # Day partition generated with two-digit formatting.
        f"hour={now_bkk.hour:02d}/"                                             # Hour partition generated with two-digit formatting.
        f"longdo_traffic_speed_{now_bkk.strftime('%Y%m%d_%H%M%S')}.json"        # Unique JSON filename generated from timestamp.
    )

    s3.put_object(                                                              # Raw JSON record uploaded to Amazon S3.
        Bucket=bucket,                                                          # Target S3 bucket for project data lake.
        Key=key,                                                                # Full S3 object key including raw partition path and filename.
        Body=json.dumps(record, ensure_ascii=False, indent=2).encode("utf-8"),  # JSON body encoded as UTF-8 while preserving Thai characters.
        ContentType="application/json",                                         # Object content type set for correct metadata in S3.
    )

    return {                                                                    # Lambda response returned to EventBridge/manual test execution.
        "statusCode":             200,                                          # Success status returned when S3 upload completes.
        "s3_bucket":              bucket,                                       # Bucket name returned for quick verification.
        "s3_key":                 key,                                          # S3 object key returned for locating the created raw file.
        "collected_at_bangkok":   record["collected_at_bangkok"],               # Collection timestamp returned for verification.
        "point_count":            len(POINTS),                                  # Number of collected points returned for verification.
    }