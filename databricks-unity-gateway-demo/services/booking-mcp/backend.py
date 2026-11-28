"""Start the original MCP implementation using only injected service settings."""
import os
from booking_mcp import BackendSettings, create_server


def main():
    if os.environ.get("MALLORCA_AUTH_MODE", "oauth-m2m") != "oauth-m2m":
        raise RuntimeError("The deployed backend requires oauth-m2m")
    if os.environ.get("MCP_BIND_HOST", "127.0.0.1") != "127.0.0.1":
        raise RuntimeError("The deployed backend must bind to loopback")
    settings = BackendSettings.from_env()
    create_server(settings).run(transport="streamable-http")


if __name__ == "__main__":
    main()
