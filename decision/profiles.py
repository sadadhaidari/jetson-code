"""save and load checked calibration files for each person."""

from copy import deepcopy
import json
from pathlib import Path
from .calibration import validateCalibration


class ProfileStore:
    """read/write named calibrations in folder/profiles.json for one local process."""

    def __init__(self, folder):
        self.path = Path(folder) / "profiles.json"

    def read(self):
        """return the stored profile dictionary, or {} before the first save."""
        if not self.path.exists():
            return {}
        data = json.loads(self.path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("Invalid profile store")
        return data

    def list(self):
        """return person_id/name pairs for the profile picker; do not change files."""
        return [
            {"person_id": key, "name": value["name"]}
            for key, value in self.read().items()
        ]

    def load(self, person_id):
        """person id -> validated calibration copy; raise for missing/invalid data."""
        saved = self.read()[person_id]["calibration"]
        validateCalibration(saved)
        if saved["person_id"] != person_id:
            raise ValueError("Profile key does not match its calibration person_id")
        return deepcopy(saved)

    def save(self, name, calibration):
        """input: display name and complete calibration containing person_id.
        do: validate, replace that person's entry and write through a temporary file.
        return: none. invalid data raises before the accepted profile is replaced."""
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Profile name is required")
        validateCalibration(calibration)
        data = self.read()
        data[calibration["person_id"]] = {
            "name": name.strip(),
            "calibration": deepcopy(calibration),
        }
        text = json.dumps(data, indent=2, allow_nan=False)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(text, encoding="utf-8")
        temporary.replace(self.path)
