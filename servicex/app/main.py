# Copyright (c) 2022, IRIS-HEP
# All rights reserved.
#
# Redistribution and use in source and binary forms, with or without
# modification, are permitted provided that the following conditions are met:
#
# * Redistributions of source code must retain the above copyright notice, this
#   list of conditions and the following disclaimer.
#
# * Redistributions in binary form must reproduce the above copyright notice,
#   this list of conditions and the following disclaimer in the documentation
#   and/or other materials provided with the distribution.
#
# * Neither the name of the copyright holder nor the names of its
#   contributors may be used to endorse or promote products derived from
#   this software without specific prior written permission.
#
# THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
# AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
# IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
# DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE
# FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL
# DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR
# SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER
# CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY,
# OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
# OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
import os
from pathlib import Path
from typing import Optional

import rich
import typer

from servicex import servicex_client
from servicex._version import __version__
from servicex.app.cli_options import (
    backend_cli_option,
    config_file_option,
    cache_dir_option,
)
from servicex.app.datasets import datasets_app
from servicex.app.transforms import transforms_app
from servicex.app.cache import cache_app
from servicex.app.codegen import codegen_app
from servicex.app.init import init_app

app = typer.Typer(no_args_is_help=True)

app.add_typer(transforms_app)
app.add_typer(cache_app)
app.add_typer(codegen_app)
app.add_typer(datasets_app)
app.add_typer(init_app)

spec_file_arg = typer.Argument(..., help="Spec file to submit to serviceX")
ignore_cache_opt = typer.Option(
    None, "--ignore-cache", help="Ignore local cache and always submit to ServiceX"
)
hide_results_opt = typer.Option(
    False,
    "--hide-results",
    help="Exclude printing results to the console",
)


def show_version(show: bool):
    """Display the installed version and quit."""
    if show:
        rich.print(f"ServiceX {__version__}")
        raise typer.Exit()


def _display_results(out_dict):
    """Display the delivery results using rich styling."""
    from rich import get_console

    console = get_console()

    console.print("\n[bold green]✓ ServiceX Delivery Complete![/bold green]\n")

    table = rich.table.Table(
        title="Delivered Files", show_header=True, header_style="bold magenta"
    )
    table.add_column("Sample", style="cyan", no_wrap=True)
    table.add_column("File Count", justify="right", style="green")
    table.add_column("Files", style="dim")

    total_files = 0
    for sample_name, files in out_dict.items():
        if isinstance(files, servicex_client.GuardList) and files.valid():
            file_list = list(files)
            file_count = len(file_list)
            total_files += file_count

            # Show first few files with ellipsis if many
            if file_count <= 3:
                files_display = "\n".join(str(f) for f in file_list)
            else:
                files_display = "\n".join(str(f) for f in file_list[:2])
                files_display += f"\n... and {file_count - 2} more files"

            table.add_row(sample_name, str(file_count), files_display)
        else:
            # Handle error case
            table.add_row(
                sample_name, "[red]Error[/red]", "[red]Failed to retrieve files[/red]"
            )

    console.print(table)
    console.print(f"\n[bold blue]Total files delivered: {total_files}[/bold blue]\n")

# Adding new functionality, making a directory make FF use easir.
def _populate_ff_directory(
    results,
    ff_directory: str,
    version_string: Optional[str],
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

    for sample_name in results:
        try:
            record = catalog[sample_name].get_version(version_string)
        except StopIteration:
            console.print(
                f"[yellow]Warning:[/yellow] No catalog entry found for sample "
                f"'{sample_name}' (version={version_string!r}), skipping."
            )
            continue

        target_dir.mkdir(parents=True, exist_ok=True)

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
        # Write all lines at once to avoid overwriting
        lines = [
            "Hello intrepid ServiceX/FastFrames user! Once you have set up fastframes (including the envorinment), please copy/paste the following command in the fastframes directory to create all necesary metadata files for your newly-created input directory. Enjoy the histograms!",
            "",
            f"python fastframes/python/produce_metadata_files.py --root_files_folder {target_dir}",
            "",
        ]
        readme_path.write_text("\n".join(lines))

version_opt = typer.Option(None, "--version", callback=show_version, is_eager=True)


@app.callback()
def main_info(version: Optional[bool] = version_opt):
    """
    ServiceX Client
    """
    pass


@app.command()
def deliver(
    backend: Optional[str] = backend_cli_option,
    config_path: Optional[str] = config_file_option,
    spec_file: str = spec_file_arg,
    ignore_cache: Optional[bool] = ignore_cache_opt,
    hide_results: bool = hide_results_opt,
    cache_dir: Optional[str] = cache_dir_option,
    version_string: Optional[str] = typer.Option(
        None,
        "--version",
        help="Version string to record with the transform",
    ),
    ff_directory: Optional[str] = typer.Option(
        None,
        "--FFdirectory",
        help=(
            "If set, create this directory (if needed) and populate it with "
            "per-sample symlinks organised under a version-named subdirectory."
        ),
    ),
):
    """
    Deliver a file to the ServiceX cache.
    """

    print(f"Delivering {spec_file} to ServiceX cache")
    results = servicex_client.deliver(
        spec_file,
        servicex_name=backend,
        config_path=config_path,
        ignore_local_cache=ignore_cache,
        cache_dir=cache_dir,
        version=version_string,
    )
    if not hide_results:
        _display_results(results)

    if ff_directory:
        if not version_string:
            rich.get_console().print(
                "[bold red]Error:[/bold red] --FFdirectory requires --version to be set. "
                "Please re-run with a version string, e.g. --version 'fastest_frames_in_the_west'."
            )
            raise typer.Exit(code=1)
        _populate_ff_directory(results, ff_directory, version_string, cache_dir, config_path)


if __name__ == "__main__":
    app()
