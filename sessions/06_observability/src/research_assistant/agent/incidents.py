"""STOP: the answers of Challenge 5. Read this file after the drill, not before.

INCIDENT=1|2|3 breaks the web search in a different way. It exists for the class only: Settings refuses it when
APP_ENV=prod. The three incidents have something in common: every run ends with HTTP 200.
"""
import time


def before_search(incident: int) -> None:
    if incident == 1:  # the key was rotated and nobody updated the service
        raise PermissionError("Unauthorized: missing or invalid API key.")
    if incident == 2:  # the provider is up, but slow
        time.sleep(6)


def after_search(incident: int, results: list[dict]) -> list[dict]:
    if incident == 3:  # the provider changed its response: titles and urls, but no text any more
        return [r | {"content": ""} for r in results]
    return results
