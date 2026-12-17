"""Check the project interpreter and required package imports."""

from importlib import import_module
from importlib.metadata import PackageNotFoundError, version
import sys


REQUIRED_PACKAGES = {
    "streamlit": "streamlit",
    "langgraph": "langgraph",
    "langchain-core": "langchain_core",
    "python-dotenv": "dotenv",
}


def main() -> int:
    python_version = sys.version_info[:2]
    print(f"Python: {sys.version.split()[0]}")
    if python_version not in {(3, 12), (3, 13)}:
        print("ERROR: Use Python 3.12 or 3.13 for this project.")
        return 1

    missing = []
    for package_name, import_name in REQUIRED_PACKAGES.items():
        try:
            import_module(import_name)
            installed_version = version(package_name)
        except (ImportError, PackageNotFoundError) as error:
            print(f"MISSING: {package_name} ({error})")
            missing.append(package_name)
        else:
            print(f"OK: {package_name} {installed_version}")

    if missing:
        print("Install the requirements with: python -m pip install -r requirements.txt")
        return 1

    print("Environment check passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
