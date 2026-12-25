import click
import typing as t

from pathlib import Path

from . import cli, load_scans_from_file
from .scan import output_scans
from .. import DependencyScan
from ..analyse.deepscan import (DeepScanNotInstalledError, analyse_path_with_ds,
                                analyse_scan_with_ds, deepscan_feature_help,
                                require_deepscan)


_analyse_help = deepscan_feature_help('Analyze scanned dependencies or folder contents')


@cli.command('analyse', help=_analyse_help)
@cli.inout_default_options(_in=True, _out=True, _fmt=True)
@click.option('--disable-deepscan', default=False, is_flag=True,
              help='Disable scanning of the package\'s sources if available using TrustSource Deepscan')
@click.option('--disable-scanoss', default=False, is_flag=True,
              help='Disable analysing results using ScanOSS scanner')
@click.option('--scanoss-api-key', 'scanoss_api_key', type=str, required=False, help='SCANOSS API Key')
@click.option('--Xdeepscan', default=[], multiple=True,
              help='Specifies an option which should be passed to the TrustSource DeepScan')
def analyse_scan(path: Path,
                 output_path: t.Optional[Path],
                 scan_format: str,
                 disable_deepscan: bool,
                 disable_scanoss: bool,
                 scanoss_api_key: t.Optional[str],
                 xdeepscan: tuple[str, ...]):
    try:
        require_deepscan()
    except DeepScanNotInstalledError as err:
        raise click.ClickException(str(err)) from err

    # Fingerprints of the code leave the machine, so ask before anything is computed
    # (also for scans read from a file: they may already carry fingerprints)
    if not disable_scanoss:
        from ..analyse.consent import confirm_scanoss_fingerprints
        disable_scanoss = not confirm_scanoss_fingerprints()

    # SCANOSS is imported only when used, so '--disable-scanoss' works without it installed
    if not disable_scanoss:
        from ..analyse.scanoss import analyse_scan as analyse_scan_with_scanoss

    deepscan_args = list(xdeepscan)

    if not disable_deepscan:
        if disable_scanoss:
            # No consent (or SCANOSS off): no fingerprints are computed, even if requested via --Xdeepscan
            deepscan_args = [arg for arg in deepscan_args if arg != "--include-scanoss-wfp"]
        elif "--include-scanoss-wfp" not in deepscan_args:
            deepscan_args.append("--include-scanoss-wfp")

    analysed_scans = []

    if path.is_dir():
        if not disable_deepscan:
            ds_scan = analyse_path_with_ds(path, ds_args=deepscan_args)
            scan = DependencyScan(module='unknown', moduleId='unknown')
            scan.deepscans['unknown'] = ds_scan

            if not disable_scanoss:
                analyse_scan_with_scanoss(scan, scanoss_api_key)

            analysed_scans.append(scan)
    else:
        scans = load_scans_from_file(path, scan_format)

        for s in scans:
            # Apply DS analysis
            if not disable_deepscan:
                analyse_scan_with_ds(s, ds_args=deepscan_args)

            # Apply ScanOSS analysis
            if not disable_scanoss:
                analyse_scan_with_scanoss(s, scanoss_api_key)

            analysed_scans.append(s)

    output_scans(analysed_scans, output_path)
