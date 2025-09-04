"""A class for getting the difference between the running and candidate configurations using the netconf protocol."""

__author__ = "ZHEZLYAEV Aleksandr"

# -*- coding: utf-8 -*-

import typer
from ncclient.transport.errors import AuthenticationError
from ncdiff import ConfigDelta, manager
from rich import print

from NetworkDev import NetworkDevice

app = typer.Typer()


@app.command()
def get_network_dev_config_diff(
    network_dev_hostname: str = typer.Option(
        ...,
        "-h",
        "--hostname",
        prompt="Enter network device hostname",
        help="Network device hostname",
    ),
    inventory_path: str = typer.Option(
        ...,
        "-i",
        "--inventory",
        prompt="Enter ansible inventory file path",
        help="Ansible inventory file path",
    ),
    vault_path: str = typer.Option(
        ...,
        "-v",
        "--vault",
        prompt="Enter ansible vault file path",
        help="Ansible vault file path",
    ),
):
    """The function collects the candidate and running configuration from the network devices via netconf and calculates the configuration diff."""

    current_network_dev = NetworkDevice(network_dev_hostname, inventory_path, vault_path)
    current_network_dev_host_vars = current_network_dev.get_host_vars_values()

    username = current_network_dev_host_vars.get("ansible_user")
    password = current_network_dev_host_vars.get("ansible_become_password")
    netdev_ip = current_network_dev_host_vars.get("ansible_host")

    try:
        netconf_conn = manager.connect(
            host=str(netdev_ip),
            port=830,
            username=str(username),
            password=str(password),
            hostkey_verify=False,
            look_for_keys=False,
        )

        netconf_conn.scan_models()
        netconf_conn.load_model("Cisco-NX-OS-device")

        candidate_config_reply = netconf_conn.get_config(
            models=[
                "Cisco-NX-OS-device",
            ],
            source="candidate",
        )
        running_config_reply = netconf_conn.get_config(
            models=[
                "Cisco-NX-OS-device",
            ],
            source="running",
        )

        candidate_config = netconf_conn.extract_config(candidate_config_reply)
        running_config = netconf_conn.extract_config(running_config_reply)

        if running_config != candidate_config:
            diff_result = ConfigDelta(
                config_src=running_config,
                config_dst=candidate_config,
                preferred_create="create",
                preferred_replace="replace",
                preferred_delete="remove",
            )
            print(diff_result)
        else:
            print("There is no difference between the candidate and the running configuration.")

    except AuthenticationError:
        print("Authorization error")


if __name__ == "__main__":
    app()
