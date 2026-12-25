import typing as t

from pathlib import Path

from . import PackageManagerScanner, DependencyScan, Dependency

class GenericScanner(PackageManagerScanner):
    @staticmethod
    def name() -> str:
        return "Genric"

    @staticmethod
    def executable() -> t.Optional[str]:
        return None

    def accepts(self, path: Path) -> bool:
        return True

    def scan(self, src: t.Union[str, Path]) -> t.Iterable[DependencyScan]:
        from ..analyse.deepscan import analyse_path_with_ds

        path = Path(src)
        root = Dependency(name=path.name, type='unknown')
        scan = DependencyScan.from_dep(root)

        from ..analyse.consent import confirm_scanoss_fingerprints

        # Fingerprints of the code leave the machine, so ask before anything is computed
        use_scanoss = confirm_scanoss_fingerprints()

        ds = analyse_path_with_ds(path, ds_args=["--include-scanoss-wfp"] if use_scanoss else [])
        scan.deepscans[root.key] = ds

        if use_scanoss:
            from ..analyse.scanoss import analyse_scan as analyse_scan_with_scanoss
            analyse_scan_with_scanoss(scan, api_key=None)

        summary = t.cast(t.Mapping[str, t.Any], ds.summary)
        root.dependencies = [dep for purl, versions in summary.get('links', {}).items()
                             if (dep := Dependency.create_from_purl(purl, versions_override=versions))]

        return [scan]
