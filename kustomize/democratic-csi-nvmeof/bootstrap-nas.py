#!/usr/bin/env python3
"""Idempotent TrueNAS 25.10 prerequisites; dry-run unless --apply is supplied.

Requires kubectl, Python PyYAML and requests. Reads the existing CSI API key
in memory; never writes it to disk or prints it. Does not modify NFS/iSCSI.
"""
import argparse
import base64
import json
import subprocess
from urllib.parse import quote

import requests
import urllib3
import yaml

CONTEXT = "admin@magi-system"
ADDRESS = "192.168.208.110"
PORT = 4420
DATASETS = ["pool1/k8s/nvmeof", "pool1/k8s/nvmeof/vols", "pool1/k8s/nvmeof/snaps"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="create prerequisites and start NVMe target")
    args = parser.parse_args()
    result = subprocess.run(
        ["kubectl", "--context", CONTEXT, "--request-timeout=15s", "-n", "democratic-csi",
         "get", "secret", "democratic-csi-iscsi-secret", "-o", "json"],
        capture_output=True, text=True, check=True, timeout=20,
    )
    secret = json.loads(result.stdout)
    config = yaml.safe_load(base64.b64decode(secret["data"]["driver-config-file.yaml"]))
    connection = config["httpConnection"]
    if connection["host"] != "nas.furst.blue" or connection["protocol"] != "https":
        raise SystemExit("Refusing an unexpected NAS host or non-HTTPS connection")
    session = requests.Session()
    session.headers["Authorization"] = "Bearer " + connection["apiKey"]
    verify = not connection.get("allowInsecure", False)
    if not verify:
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    base = f"https://{connection['host']}:{connection.get('port', 443)}/api/v2.0"

    def api(method, path, body=None, missing_ok=False):
        response = session.request(method, base + path, json=body, verify=verify, timeout=60)
        if missing_ok and response.status_code == 404:
            return None
        if not response.ok:
            # Do not expose connection details or credential-bearing diagnostics.
            raise SystemExit(f"NAS {method} {path}: HTTP {response.status_code}")
        return response.json() if response.content else None

    for name in DATASETS:
        existing = api("GET", "/pool/dataset/id/" + quote(name, safe=""), missing_ok=True)
        if existing:
            if existing["type"] != "FILESYSTEM":
                raise SystemExit(f"Unexpected dataset type for {name}")
            print("Dataset exists:", name)
        else:
            print("Create filesystem dataset:", name)
            if args.apply:
                api("POST", "/pool/dataset", {"name": name, "type": "FILESYSTEM"})

    ports = api("GET", "/nvmet/port")
    matches = [p for p in ports if p["addr_trtype"] == "TCP"
               and p["addr_traddr"] == ADDRESS and int(p["addr_trsvcid"]) == PORT]
    if len(matches) > 1:
        raise SystemExit("Multiple matching NVMe listeners; review NAS configuration")
    listener = matches[0] if matches else None
    if not listener:
        print(f"Create NVMe/TCP listener: {ADDRESS}:{PORT}")
        if args.apply:
            listener = api("POST", "/nvmet/port", {
                "addr_trtype": "TCP", "addr_traddr": ADDRESS, "addr_trsvcid": PORT,
            })
    if listener:
        if not listener.get("enabled", True):
            raise SystemExit("Matching listener is disabled; review NAS configuration")
        print("NVMe listener API ID:", listener["id"])
        if listener["id"] != 1:
            raise SystemExit("Update nvmeof.ports in democratic-csi-nvmeof.yaml to this API ID before deployment")

    services = api("GET", "/service")
    service = next(s for s in services if s["service"] == "nvmet")
    if not service["enable"]:
        print("Enable NVMe target service at boot")
        if args.apply:
            api("PUT", f"/service/id/{service['id']}", {"enable": True})
    if service["state"] != "RUNNING":
        print("Start NVMe target service")
        if args.apply:
            api("POST", "/service/start", {"service": "nvmet"})
    print("NAS prerequisites checked" if args.apply else "Dry-run only; use --apply to make these changes")


if __name__ == "__main__":
    main()
