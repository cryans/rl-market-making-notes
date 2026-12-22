"""RL Market Making documentation entrypoint.

All the machinery lives in ``klario.sidecar``: manifest serving, registration
retries, HMAC signing and change notification. This module only states the
subsystem's identity and where its content lives, then hands control to the
core's sidecar.

If you find yourself writing transport or crypto here, something has gone wrong.
"""

from __future__ import annotations

from pathlib import Path

from klario.sidecar import DocsSidecar, SidecarSettings

# src/rl_market_making_notes/app.py -> the project root
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DOCS_DIR = PROJECT_ROOT / "docs"
NAV_FILE = PROJECT_ROOT / "nav.yml"

ENV_PREFIX = "RL_MARKET_MAKING_NOTES_"


def build_settings() -> SidecarSettings:
    """Resolve this subsystem's sidecar settings from the environment.

    Precedence, highest first: explicit overrides -> ``RL_MARKET_MAKING_NOTES_*``
    environment -> ``defaults`` below -> dataclass field defaults. So a deployment
    can move the port or retitle the section without editing this file.

    Two things are deliberately NOT set here:

    * ``core_url`` - the sidecar discovers the running core at startup. The core's
      port moves on restart, so a stored value is a guess that silently goes
      stale.
    * ``registration_token`` - falls back to the development default, which the
      local core accepts. If a core wants another value, set
      ``RL_MARKET_MAKING_NOTES_REGISTRATION_TOKEN`` for the run; never commit it.
    """
    return SidecarSettings.from_env(
        ENV_PREFIX,
        subsystem_id="rl-market-making-notes",
        display_name="One day of BTC/USDT — a data study",
        docs_dir=DOCS_DIR,
        nav_file=NAV_FILE,
        owners=("klario-data",),
        defaults={
            "port": 8105,
            "version": "0.1.0",
            "nav_label": "RL Market Making",
            "description": (
                "Binance BTC/USDT, 2022-10-01, from Crypto Lake's free sample"
            ),
        },
    )


def build_sidecar() -> DocsSidecar:
    return DocsSidecar(build_settings())


def create_app():
    """ASGI app factory, used by uvicorn and by the tests."""
    return build_sidecar().asgi_app()


def main() -> int:
    build_sidecar().run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
