"""Run The Outsider from the project root."""

from outsider.main import main
import asyncio

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nGame manually interrupted.")
