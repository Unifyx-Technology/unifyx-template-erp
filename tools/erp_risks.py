"""Map ERP risk declarations to automated product acceptance cases."""

WRITE = {"success", "authorization", "idempotency", "atomicity"}
REQUIRED = {
    "scoped": {"isolation"},
    "write": WRITE,
    "inventory": WRITE | {"concurrency"},
    "posting": WRITE | {"reversal", "reconciliation"},
}


def _names(values, allowed, field: str) -> set[str]:
    if (
        not isinstance(values, list)
        or any(not isinstance(v, str) or v not in allowed for v in values)
        or len(values) != len(set(values))
    ):
        raise ValueError(
            f"{field}: expected unique names from {sorted(allowed)}"
        )
    return set(values)


def check_risks(components: list[dict], acceptance: list[dict]) -> None:
    """Check coverage after the shared component and acceptance validation."""
    required = {}
    for component in components:
        path = component["path"]
        risks = _names(component.get("risks"), REQUIRED, f"{path} risks")
        required[path] = set().union(*(REQUIRED[risk] for risk in risks))

    covered = {path: set() for path in required}
    for item in acceptance:
        if "checks" not in item:
            continue
        path = item["component"]
        case = item.get("case")
        if path not in required:
            raise ValueError(f"Unknown ERP component: {path}")
        if "manual" in item or not isinstance(case, str) or not case.strip():
            raise ValueError(f"{path}: ERP checks require an automated case")
        checks = _names(item["checks"], required[path], f"{path} checks")
        covered[path].update(checks)

    for path, names in required.items():
        if missing := names - covered[path]:
            raise ValueError(f"{path}: missing ERP checks {sorted(missing)}")
