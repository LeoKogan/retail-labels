from setuptools import setup, find_packages

# get version from __version__ variable in retail_labels/__init__.py
from retail_labels import __version__ as version

setup(
	name="retail_labels",
	version=version,
	description="Design professional product labels with QR codes for ERPNext",
	author="Nardo",
	author_email="leo@nardo.ca",
	packages=find_packages(),
	zip_safe=False,
	include_package_data=True,
	install_requires=[
		"frappe",
		"qrcode>=7.4.2",
		"python-barcode>=0.15.1",
		"Pillow>=10.0.0",
		"reportlab>=4.0.4",
		"PyMuPDF>=1.23.0",
	]
)
