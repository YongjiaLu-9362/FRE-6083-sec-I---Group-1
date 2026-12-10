"""Fetch the pinned Kaggle AAPL archive or import a previously downloaded ZIP."""
from pathlib import Path
import argparse
import hashlib
import json
import shutil
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'data' / 'historical_options' / 'aapl_kaggle_v4'
URL = 'https://www.kaggle.com/api/v1/datasets/download/kylegraupe/aapl-options-data-2016-2020?datasetVersionNumber=4'
EXPECTED_SHA256 = '2772ca9a1c0d6852d56d0499624ccb421a1eda21e201c4e09fc8aa8b4c58380b'
FILES = ['aapl_2016_2020.csv', 'aapl_2021_2023.csv']

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, help='Use an existing ZIP instead of downloading')
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    archive = OUT / 'source.zip'
    if args.archive:
        if args.archive.resolve() != archive.resolve():
            shutil.copy2(args.archive, archive)
    elif not archive.exists():
        temp = OUT / 'source.zip.partial'
        subprocess.run(['curl', '--fail', '--location', '--retry', '2', '--output', str(temp), URL], check=True)
        temp.replace(archive)
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    if digest != EXPECTED_SHA256:
        raise ValueError('Archive checksum differs from the verified version; inspect before importing.')
    with zipfile.ZipFile(archive) as z:
        for name in FILES:
            with z.open(name) as src, (OUT / name).open('wb') as dst:
                shutil.copyfileobj(src, dst)
    (OUT / 'source_manifest.json').write_text(json.dumps({
        'dataset': 'kylegraupe/aapl-options-data-2016-2020', 'version': 4,
        'download_url': URL, 'sha256': digest, 'files': FILES,
        'license_as_listed_by_publisher': 'CC0: Public Domain',
        'note': 'Original CSVs preserved. One row contains both call and put fields. Not yet cleaned.'
    }, indent=2))
    print(f'Verified and extracted historical options into {OUT}')

if __name__ == '__main__':
    main()
