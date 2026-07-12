"""Machine-learning comparison pipeline for next-10-minute traffic-speed prediction.

Presentation role
-----------------
This file creates a time-ordered prediction target, trains multiple candidate models, compares
MAE, RMSE, and R-squared against a last-value baseline, saves the best defensible model, and
exports report tables and figures. prediction_enhanced_recommendations.py loads the saved artifact
only when the trained model satisfies the selection logic. Comments explain leakage prevention,
time-based splitting, model selection, and the limited-data interpretation required by the report.
"""

from pathlib import Path                                                       # Path library for stable project-folder navigation across terminal locations.

import joblib                                                                  # Joblib library for saving trained scikit-learn model pipelines.
import matplotlib.pyplot as plt                                                # Matplotlib library for model evaluation charts.
import numpy as np                                                             # NumPy library for numerical operations and RMSE calculation.
import pandas as pd                                                            # Pandas library for feature preparation, target creation, and metric tables.

from sklearn.compose import ColumnTransformer                                  # ColumnTransformer applies different preprocessing to numeric and categorical columns.
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor   # Tree-based regression models for non-linear traffic-speed prediction.
from sklearn.impute import SimpleImputer                                       # SimpleImputer fills missing feature values before model training.
from sklearn.linear_model import LinearRegression                              # Linear regression used as interpretable benchmark model.
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score   # Regression metrics used for model comparison.
from sklearn.neural_network import MLPRegressor                                # Small neural network model used as optional lecture-aligned experiment.
from sklearn.pipeline import Pipeline                                          # Pipeline combines preprocessing and model into one reusable object.
from sklearn.preprocessing import OneHotEncoder, StandardScaler                 # Encoders and scalers for categorical and numeric machine-learning features.


PROJECT_ROOT       = Path(__file__).resolve().parents[2]                       # Project root resolved from src/models/ script location.
INPUT_PATH         = PROJECT_ROOT / "data" / "curated" / "fuzzy_risk_scores_validated.csv"    # Validated dataset created after outlier handling.
REPORT_TABLE_DIR   = PROJECT_ROOT / "reports" / "tables"                       # Report table folder for model metrics and prediction examples.
REPORT_FIGURE_DIR  = PROJECT_ROOT / "reports" / "figures"                      # Report figure folder for model evaluation charts.
MODEL_DIR          = PROJECT_ROOT / "models"                                   # Model artifact folder for saved trained pipelines.
METRICS_OUTPUT     = REPORT_TABLE_DIR / "model_comparison_metrics.csv"          # Output table comparing model performance metrics.
PREDICTION_OUTPUT  = REPORT_TABLE_DIR / "best_model_prediction_sample.csv"      # Output table storing actual vs predicted values for the best model.
BEST_MODEL_OUTPUT  = MODEL_DIR / "best_speed_next_10min_model.pkl"              # Serialized best model pipeline saved for reuse and portfolio evidence.
TARGET_COLUMN      = "speed_next_10min"                                        # Prediction target representing next 10-minute analysis speed.
TIME_COLUMN        = "collected_at_bangkok"                                    # Timestamp column used for chronological train-test split.
POINT_COLUMN       = "point_id"                                                # Sampling point column used to create target within each point sequence.
RANDOM_STATE       = 42                                                        # Fixed random seed for reproducible model comparison.
TEST_SIZE_RATIO    = 0.20                                                      # Last 20 percent of chronological timestamps reserved as test data.
DPI                = 200                                                       # Figure export resolution for report-ready charts.

NUMERIC_FEATURES   = [                                                         # Numeric features used by machine-learning models.
    "hour",                                                                    # Hour of day captures daily traffic pattern.
    "minute",                                                                  # Minute captures 10-minute collection interval.
    "is_weekend",                                                              # Weekend flag captures weekday/weekend traffic difference.
    "is_morning_peak",                                                         # Morning peak flag captures commuting-period behavior.
    "is_evening_peak",                                                         # Evening peak flag captures evening congestion behavior.
    "is_rush_hour",                                                            # Combined rush-hour flag captures general peak-period condition.
    "analysis_speed_kmh",                                                      # Current cleaned speed acts as strongest short-term predictor.
    "analysis_speed_lag_1",                                                     # Previous 10-minute cleaned speed.
    "analysis_speed_lag_2",                                                     # Previous 20-minute cleaned speed.
    "analysis_speed_lag_3",                                                     # Previous 30-minute cleaned speed.
    "analysis_speed_rolling_30min",                                             # Rolling 30-minute average cleaned speed.
    "analysis_speed_rolling_60min",                                             # Rolling 60-minute average cleaned speed.
    "congestion_index",                                                        # Current congestion index derived from speed and free-flow baseline.
    "fuzzy_risk_score",                                                        # Current fuzzy risk score used as decision-support context.
    "queue_spillback_risk_score",                                               # Current queue-spillback risk score for crossing-specific traffic condition.
    "source_weight",                                                           # Data confidence weight based on real-time or predicted Longdo source.
    "potential_speed_outlier",                                                  # Outlier flag helps model interpret capped high-speed records.
]                                                                              # End of numeric feature list.


CATEGORICAL_FEATURES = [                                                       # Categorical features encoded using one-hot encoding.
    "point_id",                                                                 # Sampling point identifier captures location-specific traffic behavior.
    "road",                                                                     # Snapped road name captures Longdo road-segment context.
    "longdo_source",                                                            # Real-time or predicted source type captures data-source behavior.
]                                                                              # End of categorical feature list.


def to_numeric_boolean(df: pd.DataFrame, column: str) -> pd.Series:
    # Boolean-to-numeric converter.
    # Main purpose: convert True/False-style columns into 1/0 numeric features for machine learning.
    # CSV loading can convert booleans into strings, so this helper handles bool, string, integer, and missing values.

    if column not in df.columns:                                                # Missing-column check for optional boolean features.
        return pd.Series(0, index=df.index)                                     # Zero series returned when column does not exist.

    return (                                                                    # Boolean conversion result returned as integer series.
        df[column]                                                              # Source column selected.
        .fillna(False)                                                          # Missing values treated as False.
        .astype(str)                                                            # Values converted into string for consistent parsing.
        .str.strip()                                                            # Surrounding whitespace removed.
        .str.lower()                                                            # Text normalized to lowercase.
        .isin(["true", "1", "yes"])                                             # True-style values detected.
        .astype(int)                                                            # Boolean result converted into 1 or 0.
    )


def load_and_prepare_dataset() -> pd.DataFrame:
    # Dataset loader and ML feature builder.
    # Main purpose: create target speed_next_10min and safe temporal features from validated traffic data.
    # Pipeline position: runs after fuzzy risk validation and recommendation generation.

    if not INPUT_PATH.exists():                                                 # Input file availability checked before model training starts.
        raise FileNotFoundError(f"Validated input file not found: {INPUT_PATH}") # Clear error raised when Step 7.5 output is missing.

    df = pd.read_csv(INPUT_PATH)                                                # Validated fuzzy risk dataset loaded into dataframe.

    df[TIME_COLUMN] = pd.to_datetime(                                           # Timestamp text converted into pandas datetime format.
        df[TIME_COLUMN],                                                        # Bangkok timestamp column selected from dataset.
        errors="coerce",                                                        # Invalid timestamps converted into missing datetime values.
    )

    df = df.sort_values([POINT_COLUMN, TIME_COLUMN]).reset_index(drop=True)      # Data sorted by point and time before target and lag creation.

    df["analysis_speed_kmh"] = pd.to_numeric(                                   # Cleaned capped speed converted into numeric format.
        df["analysis_speed_kmh"],                                               # Analysis speed column selected from validated dataset.
        errors="coerce",                                                        # Invalid values converted into missing numeric values.
    )

    df[TARGET_COLUMN] = df.groupby(POINT_COLUMN)["analysis_speed_kmh"].shift(-1) # Next 10-minute speed target created within each sampling point.
    df["analysis_speed_lag_1"] = df.groupby(POINT_COLUMN)["analysis_speed_kmh"].shift(1)    # Previous 10-minute speed feature created.
    df["analysis_speed_lag_2"] = df.groupby(POINT_COLUMN)["analysis_speed_kmh"].shift(2)    # Previous 20-minute speed feature created.
    df["analysis_speed_lag_3"] = df.groupby(POINT_COLUMN)["analysis_speed_kmh"].shift(3)    # Previous 30-minute speed feature created.
    df["analysis_speed_rolling_30min"] = (                                      # Rolling 30-minute speed feature created.
        df.groupby(POINT_COLUMN)["analysis_speed_kmh"]                          # Speed grouped by sampling point.
        .transform(lambda s: s.rolling(window=3, min_periods=1).mean())         # Three 10-minute intervals averaged.
    )

    df["analysis_speed_rolling_60min"] = (                                      # Rolling 60-minute speed feature created.
        df.groupby(POINT_COLUMN)["analysis_speed_kmh"]                          # Speed grouped by sampling point.
        .transform(lambda s: s.rolling(window=6, min_periods=1).mean())         # Six 10-minute intervals averaged.
    )

    boolean_columns = [                                                         # Boolean-style feature columns requiring conversion.
        "is_weekend",                                                           # Weekend flag.
        "is_morning_peak",                                                      # Morning peak flag.
        "is_evening_peak",                                                      # Evening peak flag.
        "is_rush_hour",                                                         # Rush hour flag.
        "potential_speed_outlier",                                              # Potential outlier flag.
    ]                                                                          # End of boolean feature list.

    for column in boolean_columns:                                              # Loop through boolean-style columns.
        df[column] = to_numeric_boolean(df, column)                             # Boolean-style value converted into numeric 1/0.

    numeric_columns = [                                                         # Numeric columns requiring stable numeric type.
        "hour",                                                                 # Hour column.
        "minute",                                                               # Minute column.
        "congestion_index",                                                     # Congestion index column.
        "fuzzy_risk_score",                                                     # Fuzzy risk score column.
        "queue_spillback_risk_score",                                           # Queue-spillback risk score column.
        "source_weight",                                                        # Source weight column.
    ]                                                                          # End of numeric conversion list.

    for column in numeric_columns:                                              # Loop through numeric columns.
        if column in df.columns:                                                # Column existence checked for compatibility.
            df[column] = pd.to_numeric(df[column], errors="coerce")             # Column converted into numeric format.

    df = df.dropna(subset=[TIME_COLUMN, TARGET_COLUMN, "analysis_speed_kmh"])    # Rows without timestamp, target, or current speed removed.

    return df                                                                   # Prepared ML dataset returned.


def chronological_train_test_split(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    # Chronological train-test splitter.
    # Main purpose: prevent future records from leaking into model training.
    # Last 20 percent of timestamps becomes test data, simulating future prediction.

    unique_times = sorted(df[TIME_COLUMN].dropna().unique())                    # Unique timestamps sorted chronologically.
    cutoff_index = int(len(unique_times) * (1 - TEST_SIZE_RATIO))               # Cutoff position calculated from test-size ratio.
    cutoff_time = unique_times[cutoff_index]                                    # Chronological cutoff timestamp selected.
    train_df = df[df[TIME_COLUMN] < cutoff_time].copy()                         # Training data selected before cutoff time.
    test_df = df[df[TIME_COLUMN] >= cutoff_time].copy()                         # Test data selected from cutoff time onward.

    return train_df, test_df                                                    # Train and test dataframes returned.


def build_preprocessor() -> ColumnTransformer:
    # Feature preprocessor builder.
    # Main purpose: scale numeric features and one-hot encode categorical features.
    # Same preprocessing is reused across Linear Regression, Random Forest, Gradient Boosting, and MLP.

    numeric_pipeline = Pipeline(                                                # Numeric preprocessing pipeline created.
        steps=[                                                                 # Numeric preprocessing steps defined.
            ("imputer", SimpleImputer(strategy="median")),                      # Missing numeric values filled with median.
            ("scaler", StandardScaler()),                                       # Numeric values standardized for linear model and neural network.
        ]
    )

    categorical_pipeline = Pipeline(                                            # Categorical preprocessing pipeline created.
        steps=[                                                                 # Categorical preprocessing steps defined.
            ("imputer", SimpleImputer(strategy="most_frequent")),               # Missing categorical values filled with most frequent value.
            ("encoder", OneHotEncoder(handle_unknown="ignore")),                # Categorical values converted into one-hot encoded features.
        ]
    )

    preprocessor = ColumnTransformer(                                           # Combined preprocessing object created.
        transformers=[                                                          # Column-specific transformers defined.
            ("numeric", numeric_pipeline, NUMERIC_FEATURES),                    # Numeric pipeline applied to numeric features.
            ("categorical", categorical_pipeline, CATEGORICAL_FEATURES),        # Categorical pipeline applied to categorical features.
        ]
    )

    return preprocessor                                                         # Preprocessor returned for model pipelines.


def build_models() -> dict:
    # Model dictionary builder.
    # Main purpose: define several models for fair comparison using the same features and split.
    # Baseline is handled separately because it does not require fitting.

    preprocessor = build_preprocessor()                                         # Shared preprocessing pipeline created.

    models = {                                                                 # Model dictionary created for comparison.
        "Linear Regression": Pipeline(                                          # Interpretable linear benchmark model.
            steps=[
                ("preprocessor", preprocessor),                                 # Shared preprocessing applied.
                ("model", LinearRegression()),                                  # Linear regression estimator used.
            ]
        ),
        "Random Forest": Pipeline(                                              # Non-linear tree ensemble model.
            steps=[
                ("preprocessor", preprocessor),                                 # Shared preprocessing applied.
                ("model", RandomForestRegressor(                                # Random forest regressor configured.
                    n_estimators=300,                                           # Number of trees used for stable prediction.
                    random_state=RANDOM_STATE,                                  # Random seed fixed for reproducibility.
                    min_samples_leaf=3,                                         # Minimum leaf size reduces overfitting on small dataset.
                    n_jobs=-1,                                                  # All available CPU cores used for training.
                )),
            ]
        ),
        "Gradient Boosting": Pipeline(                                          # Boosted tree model for non-linear pattern learning.
            steps=[
                ("preprocessor", preprocessor),                                 # Shared preprocessing applied.
                ("model", GradientBoostingRegressor(                            # Gradient boosting regressor configured.
                    random_state=RANDOM_STATE,                                  # Random seed fixed for reproducibility.
                    n_estimators=200,                                           # Number of boosting stages.
                    learning_rate=0.05,                                         # Smaller learning rate improves generalization.
                    max_depth=3,                                                # Tree depth limited to reduce overfitting.
                )),
            ]
        ),
        "MLP Neural Network": Pipeline(                                         # Small neural network experiment aligned with AI lecture concept.
            steps=[
                ("preprocessor", preprocessor),                                 # Shared preprocessing applied.
                ("model", MLPRegressor(                                         # Multi-layer perceptron regressor configured.
                    hidden_layer_sizes=(32, 16),                                # Small network used due to limited dataset size.
                    activation="relu",                                          # ReLU activation used for non-linear learning.
                    solver="adam",                                              # Adam optimizer used for neural network training.
                    max_iter=1000,                                              # Maximum training iterations.
                    early_stopping=True,                                        # Early stopping reduces overfitting.
                    random_state=RANDOM_STATE,                                  # Random seed fixed for reproducibility.
                )),
            ]
        ),
    }

    return models                                                               # Model dictionary returned.


def evaluate_predictions(model_name: str, y_true: pd.Series, y_pred: np.ndarray) -> dict:
    # Regression metric evaluator.
    # Main purpose: calculate MAE, RMSE, and R² for each model.
    # Lower MAE/RMSE is better; higher R² is better.

    mae = mean_absolute_error(y_true, y_pred)                                   # Mean Absolute Error calculated in km/h.
    rmse = np.sqrt(mean_squared_error(y_true, y_pred))                          # Root Mean Squared Error calculated in km/h.
    r2 = r2_score(y_true, y_pred)                                               # R² score calculated for explained variance.

    return {                                                                    # Metric row returned as dictionary.
        "model": model_name,                                                     # Model name stored.
        "mae_kmh": round(mae, 4),                                                # MAE rounded for report table.
        "rmse_kmh": round(rmse, 4),                                              # RMSE rounded for report table.
        "r2_score": round(r2, 4),                                                # R² rounded for report table.
    }


def make_model_comparison_chart(metrics_df: pd.DataFrame) -> None:
    # Model-comparison chart.
    # Main purpose: compare RMSE across baseline and ML models.
    # Chart helps justify final model selection in the report.

    chart_data = metrics_df.sort_values("rmse_kmh", ascending=True)             # Models sorted by RMSE from best to worst.

    plt.figure(figsize=(12, 6))                                                  # New single figure created for RMSE comparison.
    plt.bar(chart_data["model"], chart_data["rmse_kmh"])                        # Bar chart generated using RMSE values.
    plt.title("Model Comparison for Next 10-Minute Speed Prediction")            # Chart title added for report interpretation.
    plt.xlabel("Model")                                                          # X-axis label added for model names.
    plt.ylabel("RMSE (km/h)")                                                     # Y-axis label added with metric unit.
    plt.xticks(rotation=20, ha="right")                                          # Model labels rotated to avoid overlap.
    plt.grid(axis="y", alpha=0.3)                                                # Light horizontal grid added for comparison.
    plt.tight_layout()                                                           # Layout adjusted to reduce label cutoff.
    plt.savefig(REPORT_FIGURE_DIR / "model_comparison_rmse.png", dpi=DPI, bbox_inches="tight")    # Chart saved to report figures folder.
    plt.close()                                                                  # Figure closed after export.


def make_actual_vs_predicted_chart(prediction_df: pd.DataFrame, best_model_name: str) -> None:
    # Actual-vs-predicted chart.
    # Main purpose: visualize prediction quality of the best-performing model.
    # Points closer to the diagonal line indicate better prediction accuracy.

    plt.figure(figsize=(8, 8))                                                   # New single square figure created for actual-vs-predicted plot.
    plt.scatter(prediction_df["actual_speed_next_10min"], prediction_df["predicted_speed_next_10min"], alpha=0.6)    # Actual and predicted values plotted.

    min_value = min(                                                             # Minimum axis value calculated from actual and predicted values.
        prediction_df["actual_speed_next_10min"].min(),                         # Minimum actual target value.
        prediction_df["predicted_speed_next_10min"].min(),                      # Minimum predicted target value.
    )

    max_value = max(                                                             # Maximum axis value calculated from actual and predicted values.
        prediction_df["actual_speed_next_10min"].max(),                         # Maximum actual target value.
        prediction_df["predicted_speed_next_10min"].max(),                      # Maximum predicted target value.
    )

    plt.plot([min_value, max_value], [min_value, max_value], linestyle="--")     # Perfect prediction diagonal reference line added.
    plt.title(f"Actual vs Predicted Speed: {best_model_name}")                   # Chart title added with best model name.
    plt.xlabel("Actual Speed Next 10 Minutes (km/h)")                            # X-axis label added with target unit.
    plt.ylabel("Predicted Speed Next 10 Minutes (km/h)")                         # Y-axis label added with prediction unit.
    plt.grid(True, alpha=0.3)                                                    # Light grid added for visual interpretation.
    plt.tight_layout()                                                           # Layout adjusted before saving.
    plt.savefig(REPORT_FIGURE_DIR / "actual_vs_predicted_best_model.png", dpi=DPI, bbox_inches="tight")    # Chart saved to report figures folder.
    plt.close()                                                                  # Figure closed after export.


def main() -> None:
    # Main model-comparison pipeline.
    # Pipeline position: runs after recommendation engine and validation charts.
    # Output provides predictive analytics evidence for the smart-intersection decision-support system.

    REPORT_TABLE_DIR.mkdir(parents=True, exist_ok=True)                         # Report table folder created when missing.
    REPORT_FIGURE_DIR.mkdir(parents=True, exist_ok=True)                        # Report figure folder created when missing.
    MODEL_DIR.mkdir(parents=True, exist_ok=True)                                # Model artifact folder created when missing.

    df = load_and_prepare_dataset()                                             # ML-ready dataset loaded and target features created.
    train_df, test_df = chronological_train_test_split(df)                       # Chronological train-test split created.
    X_train = train_df[NUMERIC_FEATURES + CATEGORICAL_FEATURES]                 # Training feature matrix selected.
    y_train = train_df[TARGET_COLUMN]                                           # Training target selected.
    X_test = test_df[NUMERIC_FEATURES + CATEGORICAL_FEATURES]                   # Test feature matrix selected.
    y_test = test_df[TARGET_COLUMN]                                             # Test target selected.

    metrics = []                                                                # List for storing model metric dictionaries.
    baseline_pred = X_test["analysis_speed_kmh"].to_numpy()                     # Last-value baseline uses current speed as next-speed prediction.
    metrics.append(evaluate_predictions("Last Value Baseline", y_test, baseline_pred))    # Baseline metrics calculated and stored.
    models = build_models()                                                     # ML model pipelines created.
    fitted_models = {}                                                          # Dictionary for storing trained model pipelines.
    model_predictions = {                                                       # Dictionary for storing prediction arrays.
        "Last Value Baseline": baseline_pred                                    # Baseline predictions stored.
    }

    for model_name, model in models.items():                                    # Loop through each configured ML model.
        print(f"Training model: {model_name}")                                  # Training progress printed to terminal.
        model.fit(X_train, y_train)                                             # Model pipeline trained on training data.
        predictions = model.predict(X_test)                                     # Test-set predictions generated.
        metrics.append(evaluate_predictions(model_name, y_test, predictions))   # Evaluation metrics calculated and stored.
        fitted_models[model_name] = model                                       # Trained model stored for possible saving.
        model_predictions[model_name] = predictions                             # Prediction array stored for best-model chart.

    metrics_df = pd.DataFrame(metrics)                                          # Metrics list converted into dataframe.
    metrics_df = metrics_df.sort_values("rmse_kmh", ascending=True).reset_index(drop=True)    # Models sorted by RMSE from best to worst.
    best_model_name = metrics_df.iloc[0]["model"]                               # Best model selected by lowest RMSE.
    best_predictions = model_predictions[best_model_name]                       # Best model predictions selected for chart and output table.
    prediction_df = test_df[[TIME_COLUMN, POINT_COLUMN, "road", "analysis_speed_kmh", TARGET_COLUMN]].copy()    # Test metadata and target selected.

    prediction_df = prediction_df.rename(                                       # Output columns renamed for clearer report interpretation.
        columns={
            TARGET_COLUMN: "actual_speed_next_10min",                           # Target column renamed to actual speed.
            "analysis_speed_kmh": "current_analysis_speed_kmh",                 # Current speed column renamed.
        }
    )

    prediction_df["predicted_speed_next_10min"] = best_predictions              # Best model prediction column added.

    prediction_df["absolute_error_kmh"] = (                                      # Absolute prediction error calculated.
        prediction_df["actual_speed_next_10min"] - prediction_df["predicted_speed_next_10min"]    # Difference between actual and predicted speed.
    ).abs().round(4)                                                            # Absolute error rounded for table readability.

    metrics_df.to_csv(                                                          # Model comparison metrics exported.
        METRICS_OUTPUT,                                                         # Metrics output path.
        index=False,                                                            # Pandas index excluded from CSV output.
        encoding="utf-8-sig",                                                   # UTF-8 with BOM used for Excel compatibility.
    )

    prediction_df.to_csv(                                                       # Best model prediction sample exported.
        PREDICTION_OUTPUT,                                                      # Prediction output path.
        index=False,                                                            # Pandas index excluded from CSV output.
        encoding="utf-8-sig",                                                   # UTF-8 with BOM used for Excel compatibility.
    )

    make_model_comparison_chart(metrics_df)                                     # RMSE comparison chart generated.

    make_actual_vs_predicted_chart(prediction_df, best_model_name)              # Actual-vs-predicted chart generated for best model.

    if best_model_name != "Last Value Baseline":                                # Trained model artifact saved only when best model is not simple baseline.
        joblib.dump(fitted_models[best_model_name], BEST_MODEL_OUTPUT)          # Best trained model pipeline saved to models folder.

    print("Model comparison completed successfully.")                            # Console confirmation for successful model-comparison pipeline.
    print(f"Training rows: {len(train_df)}")                                     # Number of training rows printed.
    print(f"Testing rows: {len(test_df)}")                                       # Number of testing rows printed.
    print(f"Best model: {best_model_name}")                                      # Best model name printed.
    print(f"Metrics output: {METRICS_OUTPUT}")                                   # Metrics table output path printed.
    print(f"Prediction output: {PREDICTION_OUTPUT}")                             # Prediction table output path printed.
    print(f"Best model artifact: {BEST_MODEL_OUTPUT}")                           # Model artifact output path printed.


if __name__ == "__main__":                                                       # Direct script execution guard.
    main()                                                                      # Main model-comparison pipeline executed when script runs from terminal.