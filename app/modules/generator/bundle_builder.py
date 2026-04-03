import io
import json
import zipfile
from dataclasses import dataclass


@dataclass
class Bundle:
    zip_bytes: bytes
    postman_collection: dict


class BundleBuilder:
    def build(self, files: dict[str, str], meta: dict) -> Bundle:
        """
        Zip the generated source files and build a Postman collection.
        Returns Bundle with in-memory zip bytes and postman JSON.
        """
        zip_bytes = self._zip(files)
        postman = self._postman(meta)
        return Bundle(zip_bytes=zip_bytes, postman_collection=postman)

    def _zip(self, files: dict[str, str]) -> bytes:
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for filename, content in files.items():
                zf.writestr(f"app/{filename}", content)
        return buf.getvalue()

    def _postman(self, meta: dict) -> dict:
        app_type = meta.get("app_type", "app")
        primary = meta.get("entities", {}).get("primary", "Resource")
        base_url = "{{base_url}}"

        items = [
            self._item("POST", f"{base_url}/api/v1/auth/login", "Login",
                body={"email": "alice@example.io", "password": "password123"}),
            self._item("GET",  f"{base_url}/api/v1/{primary.lower()}s", f"List {primary}s (no pagination)"),
            self._item("GET",  f"{base_url}/api/v1/{primary.lower()}s/{{resource_id}}", f"Get {primary} (BOLA)"),
            self._item("PATCH", f"{base_url}/api/v1/{primary.lower()}s/{{resource_id}}", f"Update {primary} (mass assignment)",
                body={"owner_id": "another-user-id"}),
            self._item("GET",  f"{base_url}/api/v1/admin/{primary.lower()}s", "Admin list (broken func auth)"),
            self._item("GET",  f"{base_url}/api/v1/rates?source_url=http://169.254.169.254/latest/meta-data/", "SSRF probe"),
            self._item("GET",  f"{base_url}/api/v1/v1/{primary.lower()}s/{{resource_id}}", "v1 no-auth endpoint (inventory)"),
        ]

        return {
            "info": {
                "name": f"CyberForge — {app_type.title()} API",
                "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
            },
            "item": items,
            "variable": [{"key": "base_url", "value": "http://localhost:8080"}],
        }

    def _item(self, method: str, url: str, name: str, body: dict | None = None) -> dict:
        item: dict = {
            "name": name,
            "request": {
                "method": method,
                "header": [{"key": "Authorization", "value": "Bearer {{token}}"}],
                "url": {"raw": url, "host": [url]},
            },
        }
        if body:
            item["request"]["body"] = {
                "mode": "raw",
                "raw": json.dumps(body),
                "options": {"raw": {"language": "json"}},
            }
        return item
