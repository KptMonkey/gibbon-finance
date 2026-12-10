"""Write the JSON Schema of the API models. The TypeScript types are generated from it.

Usage: python -m gibbon_finance.api.schema PATH
"""

import json
import sys
from pathlib import Path

from pydantic.json_schema import models_json_schema

from gibbon_finance.api.models import (
    ApiError,
    DashboardResponse,
    ExposureRequest,
    ExposureResponse,
    GoalImageUploaded,
    GoalResponse,
    GoalSettings,
    ImportResponse,
    PlanResponse,
    ScopeResponse,
    StrategiesRequest,
    StrategiesResponse,
)


def main() -> None:
    if len(sys.argv) != 2:
        print("usage: python -m gibbon_finance.api.schema PATH", file=sys.stderr)
        sys.exit(2)
    out = Path(sys.argv[1])
    # "serialization" mode: Decimal becomes a string, matching the JSON that the API sends.
    _, schema = models_json_schema(
        [
            (ImportResponse, "serialization"),
            (ApiError, "serialization"),
            (DashboardResponse, "serialization"),
            (ScopeResponse, "serialization"),
            (StrategiesRequest, "serialization"),
            (ExposureRequest, "serialization"),
            (ExposureResponse, "serialization"),
            (GoalSettings, "serialization"),
            (GoalResponse, "serialization"),
            (GoalImageUploaded, "serialization"),
            (StrategiesResponse, "serialization"),
            (PlanResponse, "serialization"),
        ]
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(schema, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
