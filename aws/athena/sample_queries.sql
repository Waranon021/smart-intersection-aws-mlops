-- ============================================================
-- Smart Intersection Athena Sample Queries
-- Database: smart_intersection_makkasan_athena_db
-- Main table: prediction_enhanced_recommendations
-- Purpose: SQL evidence for AWS Glue + Athena analytics layer
-- ============================================================


-- Pipeline connection: curated CSV files are uploaded to S3, registered through AWS Glue,
-- and queried here as cloud evidence for dashboard and report validation.
-- SUMO result CSV files are local outputs in the current extension and require separate S3/Glue
-- table registration before Athena queries can reference them.
-- Comment syntax uses double hyphens because SQL does not use Python-style hash comments.

-- ============================================================
-- 01 Validation & Table Health
-- ============================================================

-- Query 01: Validate main Athena table row count
SELECT COUNT(*) AS row_count
FROM prediction_enhanced_recommendations;


-- Query 02: Validate important Athena table row counts
SELECT 'prediction_enhanced_recommendations' AS table_name, COUNT(*) AS row_count
FROM prediction_enhanced_recommendations

UNION ALL

SELECT 'intersection_recommendations' AS table_name, COUNT(*) AS row_count
FROM intersection_recommendations

UNION ALL

SELECT 'fuzzy_risk_scores_validated' AS table_name, COUNT(*) AS row_count
FROM fuzzy_risk_scores_validated

UNION ALL

SELECT 'congestion_features' AS table_name, COUNT(*) AS row_count
FROM congestion_features

UNION ALL

SELECT 'prediction_enhanced_summary_by_point' AS table_name, COUNT(*) AS row_count
FROM prediction_enhanced_summary_by_point

UNION ALL

SELECT 'hourly_intersection_recommendations' AS table_name, COUNT(*) AS row_count
FROM hourly_intersection_recommendations;


-- Query 03: Preview main analytical table
SELECT
  collected_at_bangkok,
  point_id,
  CASE
    WHEN road = 'ถนนอโศก-ดินแดง' THEN 'Asok-Din Daeng Road'
    WHEN road = 'ถนนกำแพงเพชร 7' THEN 'Kamphaeng Phet 7 Road'
    WHEN road = 'ถนนเชื่อมต่อ' THEN 'Connector Road'
    ELSE road
  END AS road_english,
  analysis_speed_kmh,
  fuzzy_risk_score,
  predicted_speed_next_10min,
  prediction_enhanced_state,
  prediction_enhanced_priority
FROM prediction_enhanced_recommendations
ORDER BY collected_at_bangkok
LIMIT 25;


-- Query 04: Check available dates and collection period
SELECT
  MIN(date) AS first_collection_date,
  MAX(date) AS last_collection_date,
  COUNT(DISTINCT date) AS number_of_collection_days,
  COUNT(*) AS total_records
FROM prediction_enhanced_recommendations;


-- Query 05: Check table schema through non-null coverage
SELECT
  COUNT(*) AS total_rows,
  COUNT(collected_at_bangkok) AS timestamp_non_null,
  COUNT(point_id) AS point_id_non_null,
  COUNT(analysis_speed_kmh) AS analysis_speed_non_null,
  COUNT(fuzzy_risk_score) AS fuzzy_risk_non_null,
  COUNT(predicted_speed_next_10min) AS predicted_speed_non_null,
  COUNT(proactive_action_recommendation) AS action_recommendation_non_null
FROM prediction_enhanced_recommendations;


-- ============================================================
-- 02 Traffic & Congestion Analytics
-- ============================================================

-- Query 06: Average speed, fuzzy risk, and predicted speed by sampling point
SELECT
  point_id,
  CASE
    WHEN road = 'ถนนอโศก-ดินแดง' THEN 'Asok-Din Daeng Road'
    WHEN road = 'ถนนกำแพงเพชร 7' THEN 'Kamphaeng Phet 7 Road'
    WHEN road = 'ถนนเชื่อมต่อ' THEN 'Connector Road'
    ELSE road
  END AS road_english,
  COUNT(*) AS sample_count,
  ROUND(AVG(analysis_speed_kmh), 2) AS avg_speed_kmh,
  ROUND(AVG(fuzzy_risk_score), 2) AS avg_fuzzy_risk_score,
  ROUND(AVG(predicted_speed_next_10min), 2) AS avg_predicted_speed_next_10min
FROM prediction_enhanced_recommendations
GROUP BY
  point_id,
  CASE
    WHEN road = 'ถนนอโศก-ดินแดง' THEN 'Asok-Din Daeng Road'
    WHEN road = 'ถนนกำแพงเพชร 7' THEN 'Kamphaeng Phet 7 Road'
    WHEN road = 'ถนนเชื่อมต่อ' THEN 'Connector Road'
    ELSE road
  END
ORDER BY avg_fuzzy_risk_score DESC;


-- Query 07: Top lowest-speed hours across all sampling points
SELECT
  date,
  hour,
  point_id,
  CASE
    WHEN road = 'ถนนอโศก-ดินแดง' THEN 'Asok-Din Daeng Road'
    WHEN road = 'ถนนกำแพงเพชร 7' THEN 'Kamphaeng Phet 7 Road'
    WHEN road = 'ถนนเชื่อมต่อ' THEN 'Connector Road'
    ELSE road
  END AS road_english,
  COUNT(*) AS sample_count,
  ROUND(AVG(analysis_speed_kmh), 2) AS avg_speed_kmh,
  ROUND(AVG(fuzzy_risk_score), 2) AS avg_fuzzy_risk_score
FROM prediction_enhanced_recommendations
GROUP BY
  date,
  hour,
  point_id,
  CASE
    WHEN road = 'ถนนอโศก-ดินแดง' THEN 'Asok-Din Daeng Road'
    WHEN road = 'ถนนกำแพงเพชร 7' THEN 'Kamphaeng Phet 7 Road'
    WHEN road = 'ถนนเชื่อมต่อ' THEN 'Connector Road'
    ELSE road
  END
ORDER BY avg_speed_kmh ASC
LIMIT 30;


-- Query 08: Congestion feature check by sampling point
SELECT
  point_id,
  CASE
    WHEN road = 'ถนนอโศก-ดินแดง' THEN 'Asok-Din Daeng Road'
    WHEN road = 'ถนนกำแพงเพชร 7' THEN 'Kamphaeng Phet 7 Road'
    WHEN road = 'ถนนเชื่อมต่อ' THEN 'Connector Road'
    ELSE road
  END AS road_english,
  COUNT(*) AS sample_count,
  ROUND(AVG(speed_kmh), 2) AS avg_raw_speed_kmh,
  ROUND(AVG(congestion_index), 2) AS avg_congestion_index,
  ROUND(MAX(congestion_index), 2) AS max_congestion_index,
  SUM(CASE WHEN congestion_level = 'severe' THEN 1 ELSE 0 END) AS severe_congestion_count,
  SUM(CASE WHEN congestion_level = 'high' THEN 1 ELSE 0 END) AS high_congestion_count
FROM congestion_features
GROUP BY
  point_id,
  CASE
    WHEN road = 'ถนนอโศก-ดินแดง' THEN 'Asok-Din Daeng Road'
    WHEN road = 'ถนนกำแพงเพชร 7' THEN 'Kamphaeng Phet 7 Road'
    WHEN road = 'ถนนเชื่อมต่อ' THEN 'Connector Road'
    ELSE road
  END
ORDER BY avg_congestion_index DESC;


-- Query 09: Rush-hour versus non-rush-hour traffic condition
SELECT
  point_id,
  CASE
    WHEN road = 'ถนนอโศก-ดินแดง' THEN 'Asok-Din Daeng Road'
    WHEN road = 'ถนนกำแพงเพชร 7' THEN 'Kamphaeng Phet 7 Road'
    WHEN road = 'ถนนเชื่อมต่อ' THEN 'Connector Road'
    ELSE road
  END AS road_english,
  CASE
    WHEN lower(CAST(is_rush_hour AS varchar)) = 'true' THEN 'Rush Hour'
    ELSE 'Non-Rush Hour'
  END AS period_type,
  COUNT(*) AS sample_count,
  ROUND(AVG(analysis_speed_kmh), 2) AS avg_speed_kmh,
  ROUND(AVG(fuzzy_risk_score), 2) AS avg_fuzzy_risk_score,
  ROUND(AVG(predicted_speed_next_10min), 2) AS avg_predicted_speed_next_10min
FROM prediction_enhanced_recommendations
GROUP BY
  point_id,
  CASE
    WHEN road = 'ถนนอโศก-ดินแดง' THEN 'Asok-Din Daeng Road'
    WHEN road = 'ถนนกำแพงเพชร 7' THEN 'Kamphaeng Phet 7 Road'
    WHEN road = 'ถนนเชื่อมต่อ' THEN 'Connector Road'
    ELSE road
  END,
  CASE
    WHEN lower(CAST(is_rush_hour AS varchar)) = 'true' THEN 'Rush Hour'
    ELSE 'Non-Rush Hour'
  END
ORDER BY point_id, period_type;


-- Query 10: Hour-of-day average speed across all points
SELECT
  hour,
  COUNT(*) AS sample_count,
  ROUND(AVG(analysis_speed_kmh), 2) AS avg_speed_kmh,
  ROUND(AVG(fuzzy_risk_score), 2) AS avg_fuzzy_risk_score,
  ROUND(AVG(predicted_speed_next_10min), 2) AS avg_predicted_speed_next_10min
FROM prediction_enhanced_recommendations
GROUP BY hour
ORDER BY hour;


-- Query 11: Hour-of-day average speed by sampling point
SELECT
  hour,
  point_id,
  COUNT(*) AS sample_count,
  ROUND(AVG(analysis_speed_kmh), 2) AS avg_speed_kmh,
  ROUND(AVG(fuzzy_risk_score), 2) AS avg_fuzzy_risk_score
FROM prediction_enhanced_recommendations
GROUP BY hour, point_id
ORDER BY point_id, hour;


-- Query 12: Day-by-day average traffic condition
SELECT
  date,
  COUNT(*) AS sample_count,
  ROUND(AVG(analysis_speed_kmh), 2) AS avg_speed_kmh,
  ROUND(AVG(fuzzy_risk_score), 2) AS avg_fuzzy_risk_score,
  ROUND(AVG(queue_spillback_risk_score), 2) AS avg_queue_spillback_risk_score
FROM prediction_enhanced_recommendations
GROUP BY date
ORDER BY date;


-- ============================================================
-- 03 Fuzzy Risk & Safety
-- ============================================================

-- Query 13: Hourly risk trend at Makkasan crossing
SELECT
  date,
  hour,
  COUNT(*) AS sample_count,
  ROUND(AVG(analysis_speed_kmh), 2) AS avg_speed_kmh,
  ROUND(AVG(fuzzy_risk_score), 2) AS avg_risk_score,
  ROUND(AVG(queue_spillback_risk_score), 2) AS avg_queue_spillback_risk_score,
  ROUND(AVG(predicted_speed_next_10min), 2) AS avg_predicted_speed
FROM prediction_enhanced_recommendations
WHERE point_id = 'makkasan_crossing_reference'
GROUP BY date, hour
ORDER BY date, hour;


-- Query 14: Top highest-risk hours at the main crossing
SELECT
  date,
  hour,
  COUNT(*) AS sample_count,
  ROUND(AVG(analysis_speed_kmh), 2) AS avg_speed_kmh,
  ROUND(AVG(fuzzy_risk_score), 2) AS avg_fuzzy_risk_score,
  ROUND(MAX(fuzzy_risk_score), 2) AS max_fuzzy_risk_score,
  ROUND(AVG(queue_spillback_risk_score), 2) AS avg_queue_spillback_risk_score
FROM prediction_enhanced_recommendations
WHERE point_id = 'makkasan_crossing_reference'
GROUP BY date, hour
ORDER BY avg_fuzzy_risk_score DESC
LIMIT 20;


-- Query 15: Critical or proactive crossing-protection records
SELECT
  collected_at_bangkok,
  point_id,
  CASE
    WHEN road = 'ถนนอโศก-ดินแดง' THEN 'Asok-Din Daeng Road'
    WHEN road = 'ถนนกำแพงเพชร 7' THEN 'Kamphaeng Phet 7 Road'
    WHEN road = 'ถนนเชื่อมต่อ' THEN 'Connector Road'
    ELSE road
  END AS road_english,
  analysis_speed_kmh,
  predicted_speed_next_10min,
  fuzzy_risk_score,
  queue_spillback_risk_score,
  operational_state,
  prediction_enhanced_state,
  proactive_action_recommendation
FROM prediction_enhanced_recommendations
WHERE prediction_enhanced_state IN (
  'critical_crossing_protection',
  'proactive_crossing_protection_warning'
)
ORDER BY collected_at_bangkok;


-- Query 16: Validated fuzzy risk and outlier check
SELECT
  point_id,
  CASE
    WHEN road = 'ถนนอโศก-ดินแดง' THEN 'Asok-Din Daeng Road'
    WHEN road = 'ถนนกำแพงเพชร 7' THEN 'Kamphaeng Phet 7 Road'
    WHEN road = 'ถนนเชื่อมต่อ' THEN 'Connector Road'
    ELSE road
  END AS road_english,
  COUNT(*) AS sample_count,
  ROUND(AVG(speed_kmh), 2) AS avg_raw_speed_kmh,
  ROUND(AVG(analysis_speed_kmh), 2) AS avg_capped_speed_kmh,
  SUM(
    CASE
      WHEN lower(CAST(potential_speed_outlier AS varchar)) = 'true'
      THEN 1
      ELSE 0
    END
  ) AS potential_speed_outlier_count,
  ROUND(AVG(fuzzy_risk_score), 2) AS avg_fuzzy_risk_score
FROM fuzzy_risk_scores_validated
GROUP BY
  point_id,
  CASE
    WHEN road = 'ถนนอโศก-ดินแดง' THEN 'Asok-Din Daeng Road'
    WHEN road = 'ถนนกำแพงเพชร 7' THEN 'Kamphaeng Phet 7 Road'
    WHEN road = 'ถนนเชื่อมต่อ' THEN 'Connector Road'
    ELSE road
  END
ORDER BY potential_speed_outlier_count DESC;


-- Query 17: Fuzzy risk level distribution
SELECT
  risk_level,
  COUNT(*) AS record_count,
  ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER (), 2) AS percentage
FROM prediction_enhanced_recommendations
GROUP BY risk_level
ORDER BY record_count DESC;


-- Query 18: Risk level distribution by sampling point
SELECT
  point_id,
  risk_level,
  COUNT(*) AS record_count
FROM prediction_enhanced_recommendations
GROUP BY point_id, risk_level
ORDER BY point_id, record_count DESC;


-- Query 19: Queue-spillback risk summary by point
SELECT
  point_id,
  CASE
    WHEN road = 'ถนนอโศก-ดินแดง' THEN 'Asok-Din Daeng Road'
    WHEN road = 'ถนนกำแพงเพชร 7' THEN 'Kamphaeng Phet 7 Road'
    WHEN road = 'ถนนเชื่อมต่อ' THEN 'Connector Road'
    ELSE road
  END AS road_english,
  COUNT(*) AS sample_count,
  ROUND(AVG(queue_spillback_risk_score), 2) AS avg_queue_spillback_risk_score,
  ROUND(MAX(queue_spillback_risk_score), 2) AS max_queue_spillback_risk_score
FROM prediction_enhanced_recommendations
GROUP BY
  point_id,
  CASE
    WHEN road = 'ถนนอโศก-ดินแดง' THEN 'Asok-Din Daeng Road'
    WHEN road = 'ถนนกำแพงเพชร 7' THEN 'Kamphaeng Phet 7 Road'
    WHEN road = 'ถนนเชื่อมต่อ' THEN 'Connector Road'
    ELSE road
  END
ORDER BY avg_queue_spillback_risk_score DESC;


-- ============================================================
-- 04 ML Prediction Impact
-- ============================================================

-- Query 20: Prediction-triggered upgrades by sampling point
SELECT
  point_id,
  COUNT(*) AS sample_count,
  SUM(
    CASE
      WHEN lower(CAST(prediction_triggered_upgrade AS varchar)) = 'true'
      THEN 1
      ELSE 0
    END
  ) AS prediction_upgrade_count
FROM prediction_enhanced_recommendations
GROUP BY point_id
ORDER BY prediction_upgrade_count DESC;


-- Query 21: Current speed versus predicted next 10-minute speed
SELECT
  point_id,
  CASE
    WHEN road = 'ถนนอโศก-ดินแดง' THEN 'Asok-Din Daeng Road'
    WHEN road = 'ถนนกำแพงเพชร 7' THEN 'Kamphaeng Phet 7 Road'
    WHEN road = 'ถนนเชื่อมต่อ' THEN 'Connector Road'
    ELSE road
  END AS road_english,
  ROUND(AVG(analysis_speed_kmh), 2) AS avg_current_speed_kmh,
  ROUND(AVG(predicted_speed_next_10min), 2) AS avg_predicted_speed_next_10min,
  ROUND(AVG(predicted_speed_next_10min - analysis_speed_kmh), 2) AS avg_predicted_speed_change_kmh
FROM prediction_enhanced_recommendations
GROUP BY
  point_id,
  CASE
    WHEN road = 'ถนนอโศก-ดินแดง' THEN 'Asok-Din Daeng Road'
    WHEN road = 'ถนนกำแพงเพชร 7' THEN 'Kamphaeng Phet 7 Road'
    WHEN road = 'ถนนเชื่อมต่อ' THEN 'Connector Road'
    ELSE road
  END
ORDER BY avg_predicted_speed_change_kmh ASC;


-- Query 22: Low-speed prediction warning records
SELECT
  collected_at_bangkok,
  point_id,
  CASE
    WHEN road = 'ถนนอโศก-ดินแดง' THEN 'Asok-Din Daeng Road'
    WHEN road = 'ถนนกำแพงเพชร 7' THEN 'Kamphaeng Phet 7 Road'
    WHEN road = 'ถนนเชื่อมต่อ' THEN 'Connector Road'
    ELSE road
  END AS road_english,
  analysis_speed_kmh,
  predicted_speed_next_10min,
  predicted_congestion_index,
  prediction_enhanced_state,
  proactive_action_recommendation
FROM prediction_enhanced_recommendations
WHERE predicted_speed_next_10min <= 20
ORDER BY predicted_speed_next_10min ASC
LIMIT 50;


-- Query 23: Current operational state versus prediction-enhanced state
SELECT
  operational_state,
  prediction_enhanced_state,
  COUNT(*) AS transition_count
FROM prediction_enhanced_recommendations
GROUP BY operational_state, prediction_enhanced_state
ORDER BY transition_count DESC;


-- Query 24: Prediction-enhanced summary by point
SELECT
  point_id,
  CASE
    WHEN road = 'ถนนอโศก-ดินแดง' THEN 'Asok-Din Daeng Road'
    WHEN road = 'ถนนกำแพงเพชร 7' THEN 'Kamphaeng Phet 7 Road'
    WHEN road = 'ถนนเชื่อมต่อ' THEN 'Connector Road'
    ELSE road
  END AS road_english,
  sample_count,
  avg_current_speed_kmh,
  avg_predicted_speed_next_10min,
  avg_predicted_congestion_index,
  prediction_upgrade_count,
  max_prediction_priority,
  proactive_crossing_warning_count,
  proactive_queue_watch_count,
  proactive_monitoring_count,
  critical_current_count
FROM prediction_enhanced_summary_by_point
ORDER BY max_prediction_priority DESC, prediction_upgrade_count DESC;


-- Query 25: Predicted severe congestion records
SELECT
  collected_at_bangkok,
  point_id,
  CASE
    WHEN road = 'ถนนอโศก-ดินแดง' THEN 'Asok-Din Daeng Road'
    WHEN road = 'ถนนกำแพงเพชร 7' THEN 'Kamphaeng Phet 7 Road'
    WHEN road = 'ถนนเชื่อมต่อ' THEN 'Connector Road'
    ELSE road
  END AS road_english,
  analysis_speed_kmh,
  predicted_speed_next_10min,
  predicted_congestion_index,
  prediction_enhanced_state,
  prediction_enhanced_priority
FROM prediction_enhanced_recommendations
WHERE predicted_congestion_index >= 0.80
ORDER BY predicted_congestion_index DESC
LIMIT 50;


-- ============================================================
-- 05 Mixed-Traffic Recommendations
-- ============================================================

-- Query 26: High-priority prediction-enhanced alerts
SELECT
  collected_at_bangkok,
  point_id,
  CASE
    WHEN road = 'ถนนอโศก-ดินแดง' THEN 'Asok-Din Daeng Road'
    WHEN road = 'ถนนกำแพงเพชร 7' THEN 'Kamphaeng Phet 7 Road'
    WHEN road = 'ถนนเชื่อมต่อ' THEN 'Connector Road'
    ELSE road
  END AS road_english,
  analysis_speed_kmh,
  predicted_speed_next_10min,
  fuzzy_risk_score,
  queue_spillback_risk_score,
  prediction_enhanced_state,
  prediction_enhanced_priority,
  proactive_action_recommendation
FROM prediction_enhanced_recommendations
WHERE prediction_enhanced_priority >= 4
ORDER BY prediction_enhanced_priority DESC, fuzzy_risk_score DESC
LIMIT 30;


-- Query 27: Recommendation actions for mixed traffic
SELECT
  point_id,
  prediction_enhanced_state,
  signal_control_recommendation,
  bus_priority_recommendation,
  pedestrian_safety_recommendation,
  motorcycle_safety_recommendation,
  v2x_av_recommendation,
  COUNT(*) AS recommendation_count
FROM prediction_enhanced_recommendations
GROUP BY
  point_id,
  prediction_enhanced_state,
  signal_control_recommendation,
  bus_priority_recommendation,
  pedestrian_safety_recommendation,
  motorcycle_safety_recommendation,
  v2x_av_recommendation
ORDER BY recommendation_count DESC
LIMIT 30;


-- Query 28: Queue-spillback watch records
SELECT
  collected_at_bangkok,
  point_id,
  CASE
    WHEN road = 'ถนนอโศก-ดินแดง' THEN 'Asok-Din Daeng Road'
    WHEN road = 'ถนนกำแพงเพชร 7' THEN 'Kamphaeng Phet 7 Road'
    WHEN road = 'ถนนเชื่อมต่อ' THEN 'Connector Road'
    ELSE road
  END AS road_english,
  analysis_speed_kmh,
  fuzzy_risk_score,
  queue_spillback_risk_score,
  prediction_enhanced_state,
  proactive_action_recommendation
FROM prediction_enhanced_recommendations
WHERE prediction_enhanced_state IN (
  'queue_spillback_watch',
  'proactive_queue_spillback_watch'
)
ORDER BY queue_spillback_risk_score DESC
LIMIT 50;


-- Query 29: Hourly recommendation summary at the main crossing
SELECT
  date,
  hour,
  point_id,
  road,
  sample_count,
  avg_analysis_speed_kmh,
  avg_fuzzy_risk_score,
  max_fuzzy_risk_score,
  avg_queue_spillback_risk_score,
  max_control_priority,
  dominant_operational_state,
  critical_count,
  high_count
FROM hourly_intersection_recommendations
WHERE point_id = 'makkasan_crossing_reference'
ORDER BY date, hour;


-- Query 30: Count recommendation states by sampling point
SELECT
  point_id,
  prediction_enhanced_state,
  COUNT(*) AS state_count
FROM prediction_enhanced_recommendations
GROUP BY point_id, prediction_enhanced_state
ORDER BY point_id, state_count DESC;


-- Query 31: Highest-priority recommendation examples for presentation
SELECT
  collected_at_bangkok,
  point_id,
  CASE
    WHEN road = 'ถนนอโศก-ดินแดง' THEN 'Asok-Din Daeng Road'
    WHEN road = 'ถนนกำแพงเพชร 7' THEN 'Kamphaeng Phet 7 Road'
    WHEN road = 'ถนนเชื่อมต่อ' THEN 'Connector Road'
    ELSE road
  END AS road_english,
  prediction_enhanced_state,
  prediction_enhanced_priority,
  signal_control_recommendation,
  bus_priority_recommendation,
  pedestrian_safety_recommendation,
  motorcycle_safety_recommendation,
  v2x_av_recommendation,
  proactive_action_recommendation
FROM prediction_enhanced_recommendations
WHERE prediction_enhanced_priority = 5
ORDER BY collected_at_bangkok
LIMIT 25;


-- ============================================================
-- 06 Source Quality & Report Export
-- ============================================================

-- Query 32: Real-time versus predicted Longdo source count
SELECT
  point_id,
  longdo_source,
  COUNT(*) AS source_count
FROM prediction_enhanced_recommendations
GROUP BY point_id, longdo_source
ORDER BY point_id, source_count DESC;


-- Query 33: Average risk by Longdo source type
SELECT
  point_id,
  longdo_source,
  COUNT(*) AS sample_count,
  ROUND(AVG(analysis_speed_kmh), 2) AS avg_speed_kmh,
  ROUND(AVG(fuzzy_risk_score), 2) AS avg_fuzzy_risk_score,
  ROUND(AVG(predicted_speed_next_10min), 2) AS avg_predicted_speed_next_10min
FROM prediction_enhanced_recommendations
GROUP BY point_id, longdo_source
ORDER BY point_id, avg_fuzzy_risk_score DESC;


-- Query 34: Export-ready result summary for final report
SELECT
  point_id,
  CASE
    WHEN road = 'ถนนอโศก-ดินแดง' THEN 'Asok-Din Daeng Road'
    WHEN road = 'ถนนกำแพงเพชร 7' THEN 'Kamphaeng Phet 7 Road'
    WHEN road = 'ถนนเชื่อมต่อ' THEN 'Connector Road'
    ELSE road
  END AS road_english,
  COUNT(*) AS sample_count,
  ROUND(AVG(analysis_speed_kmh), 2) AS avg_current_speed_kmh,
  ROUND(AVG(predicted_speed_next_10min), 2) AS avg_predicted_speed_next_10min,
  ROUND(AVG(fuzzy_risk_score), 2) AS avg_fuzzy_risk_score,
  ROUND(AVG(queue_spillback_risk_score), 2) AS avg_queue_spillback_risk_score,
  SUM(
    CASE
      WHEN prediction_enhanced_priority >= 4
      THEN 1
      ELSE 0
    END
  ) AS high_priority_recommendation_count,
  SUM(
    CASE
      WHEN lower(CAST(prediction_triggered_upgrade AS varchar)) = 'true'
      THEN 1
      ELSE 0
    END
  ) AS prediction_upgrade_count
FROM prediction_enhanced_recommendations
GROUP BY
  point_id,
  CASE
    WHEN road = 'ถนนอโศก-ดินแดง' THEN 'Asok-Din Daeng Road'
    WHEN road = 'ถนนกำแพงเพชร 7' THEN 'Kamphaeng Phet 7 Road'
    WHEN road = 'ถนนเชื่อมต่อ' THEN 'Connector Road'
    ELSE road
  END
ORDER BY avg_fuzzy_risk_score DESC;


-- Query 35: Final case-study evidence table for appendix
SELECT
  collected_at_bangkok,
  point_id,
  CASE
    WHEN road = 'ถนนอโศก-ดินแดง' THEN 'Asok-Din Daeng Road'
    WHEN road = 'ถนนกำแพงเพชร 7' THEN 'Kamphaeng Phet 7 Road'
    WHEN road = 'ถนนเชื่อมต่อ' THEN 'Connector Road'
    ELSE road
  END AS road_english,
  analysis_speed_kmh,
  fuzzy_risk_score,
  queue_spillback_risk_score,
  predicted_speed_next_10min,
  prediction_enhanced_state,
  prediction_enhanced_priority,
  proactive_action_recommendation
FROM prediction_enhanced_recommendations
ORDER BY prediction_enhanced_priority DESC, fuzzy_risk_score DESC, collected_at_bangkok
LIMIT 100;
