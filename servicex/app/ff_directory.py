import os
from pathlib import Path
from typing import Optional

import rich


def populate_ff_directory(
    results,
    ff_directory: str,
    version_string: str,
    cache_dir: Optional[str],
    config_path: Optional[str],
):
    """Create FFdirectory/{version}/ and populate it with per-sample symlinks."""
    from servicex.catalog import Catalog
    from servicex.configuration import Configuration

    if cache_dir:
        cache_path = cache_dir
    else:
        config = Configuration.read(config_path)
        cache_path = config.cache_path

    catalog = Catalog(Path(cache_path))
    console = rich.get_console()

    target_dir = Path(ff_directory) / version_string
    is_new_version = not target_dir.exists()
    target_dir.mkdir(parents=True, exist_ok=True)

    for sample_name in results:
        try:
            record = catalog[sample_name].get_version(version_string)
        except StopIteration:
            console.print(
                f"[yellow]Warning:[/yellow] No catalog entry found for sample "
                f"'{sample_name}' (version={version_string!r}), skipping."
            )
            continue

        link_path = target_dir / sample_name
        if link_path.exists() or link_path.is_symlink():
            console.print(
                f"[yellow]Warning:[/yellow] Overwriting existing symlink at {link_path}."
            )
            link_path.unlink()

        os.symlink(record.data_dir, link_path)
        console.print(f"[green]Linked[/green] {link_path} → {record.data_dir}")

    if is_new_version:
        readme_path = target_dir / "ff_help.txt"
        lines = [
            "Hello intrepid ServiceX/FastFrames user! Once you have set up fastframes "
            "(including the envorinment), please copy/paste the following command in the "
            "fastframes directory to create all necesary metadata files for your "
            "newly-created input directory. Enjoy the histograms!",
            "",
            f"python fastframes/python/produce_metadata_files.py --root_files_folder {target_dir}",
            "",
        ]
        readme_path.write_text("\n".join(lines))


def compute_auto_vers(spec_file: str) -> str:
    """
    Auto-versioning based on the query.
    Returns a string of the form 'auto-XXXXXXXX'.
    """
    import hashlib
    from servicex.servicex_client import _load_ServiceXSpec

    spec = _load_ServiceXSpec(spec_file)
    selection_strings = sorted(
        {
            sample.Query.generate_selection_string()
            for sample in spec.Sample
            if sample.Query is not None
        }
    )
    digest = hashlib.md5("\n".join(selection_strings).encode()).hexdigest()[:8]
    return f"auto-{digest}"
