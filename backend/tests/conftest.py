"""Point every test at a throwaway data folder before any app module loads config."""
import os
import tempfile

os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="itm_test_")
