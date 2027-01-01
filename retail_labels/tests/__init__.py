"""Keep imports pointed at the app package when tests are discovered from inside it."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PACKAGE_INIT = (ROOT / "retail_labels" / "__init__.py").resolve()


def ensure_app_on_path():
	"""Put the repository root first so retail_labels is the app package.

	`python3 -m unittest discover -s retail_labels` puts the app folder first on
	sys.path. That folder contains an inner retail_labels package, so
	`import retail_labels.access` fails unless the repository root is first.
	"""
	root = str(ROOT)
	if root in sys.path:
		sys.path.remove(root)
	sys.path.insert(0, root)
	loaded = sys.modules.get("retail_labels")
	loaded_file = Path(getattr(loaded, "__file__", "") or "").resolve() if loaded else None
	if loaded is not None and loaded_file != PACKAGE_INIT:
		for name in list(sys.modules):
			if name == "retail_labels" or name.startswith("retail_labels."):
				if name == "retail_labels.tests" or name.startswith("retail_labels.tests."):
					continue
				del sys.modules[name]


ensure_app_on_path()
