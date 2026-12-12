from importlib import resources


def license_text() -> str:
    return resources.files("aicord").joinpath("LICENSE.txt").read_text(encoding="utf-8")
