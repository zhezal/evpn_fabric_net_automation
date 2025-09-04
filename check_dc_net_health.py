"""Class for checking the status of network device protocols."""

__author__ = "ZHEZLYAEV Aleksandr"

# -*- coding: utf-8 -*-

import typer
import xmltodict
from ansible.inventory.manager import InventoryManager
from ansible.parsing.dataloader import DataLoader
from ansible.vars.manager import VariableManager
from ncclient import manager
from rich import box, print
from rich.console import Console
from rich.progress import (BarColumn, Progress, SpinnerColumn,
                           TaskProgressColumn, TimeElapsedColumn,
                           TimeRemainingColumn)
from rich.table import Table

from NetworkDev import NetworkDevice


class NetHealthChecker:
    """The base class for generating ansible host_vars variables of a specific network device of a network evpn fabric."""

    def __init__(self, host_ip, username: str, password: str, role: str) -> None:
        """Base __init__ method."""

        self.role = role
        self.netconf_conn = manager.connect(
            host=host_ip,
            port=830,
            username=username,
            password=password,
            hostkey_verify=False,
            timeout=30,
            device_params={"name": "nexus"},
            look_for_keys=False,
        )

    @staticmethod
    def convert_asplain_to_asdot(as_number):
        """The method converts 4 byte BGP ASN ASPLAIN to ASDOT."""

        if not (isinstance(as_number, int)) or as_number < 0 or as_number > 4294967295:
            raise Exception("Invalid AS Number: must be int, must be greater than or equal to 0 and less than or equal to 4294967295")

        return "{}.{}".format(as_number // 65536, as_number % 65536)

    def get_vni_info(self) -> list:
        """The method collects and processes information about vni."""

        vni_info_rpc = open("nc_get_templates/vni_netconf_rpc.j2", "r")
        vni_info_netconf_rpc_reply = self.netconf_conn.get(("subtree", vni_info_rpc.read())).data_xml

        result_dict = xmltodict.parse(vni_info_netconf_rpc_reply)
        vni_all = result_dict["data"]["System"]["eps-items"]["epId-items"]["Ep-list"]["nws-items"]["opervni-items"]["OperNw-list"]

        vni_params_all = []

        for vni_params in vni_all:
            vni_id = vni_params["vni"]
            vni_vlan_id = vni_params["vlanBD"]
            vni_vlan_type = vni_params["type"]
            vni_vlan_state = vni_params["state"]
            vni_vrf_name = vni_params["vrfName"]
            current_vni_params = [vni_id, vni_vlan_id, vni_vlan_id, vni_vlan_type, vni_vlan_state, vni_vrf_name]
            vni_params_all.append(current_vni_params)

        return vni_params_all

    def get_nve_intf_info(self, role) -> list:
        """The method collects and processes information about nve interface parameters."""

        nve_intf_rpc = open("nc_get_templates/nve_intf_netconf_rpc.j2", "r")
        nve_intf_netconf_rpc_reply = self.netconf_conn.get(("subtree", nve_intf_rpc.read())).data_xml

        result_dict = xmltodict.parse(nve_intf_netconf_rpc_reply)

        nve_intf_name = result_dict["data"]["System"]["systemTable-items"]["vxlanTable-items"]["intf-items"]["VxlanInterfaceEntry-list"][
            "name"
        ]
        nve_intf_tep_status = result_dict["data"]["System"]["systemTable-items"]["vxlanTable-items"]["intf-items"][
            "VxlanInterfaceEntry-list"
        ]["myTepStatus"]
        nve_intf_primary_ip = result_dict["data"]["System"]["systemTable-items"]["vxlanTable-items"]["intf-items"][
            "VxlanInterfaceEntry-list"
        ]["primaryTunnelIp"]

        if self.role == "leafs":
            nve_intf_secondary_ip = result_dict["data"]["System"]["systemTable-items"]["vxlanTable-items"]["intf-items"][
                "VxlanInterfaceEntry-list"
            ]["secondaryTunnelIp"]

        nve_intf_mac = result_dict["data"]["System"]["systemTable-items"]["vxlanTable-items"]["intf-items"]["VxlanInterfaceEntry-list"][
            "localBfd-items"
        ]["mac"]

        if role == "leafs":
            nve_intf_all = [nve_intf_name, nve_intf_tep_status, nve_intf_primary_ip, nve_intf_secondary_ip, nve_intf_mac]

        elif role == "spines":
            nve_intf_all = [nve_intf_name, nve_intf_tep_status, nve_intf_primary_ip, nve_intf_mac]

        return nve_intf_all

    def get_nve_peers(self) -> list:
        """The method collects and processes information about nve peers parameters."""

        nve_peers_rpc = open("nc_get_templates/nve_peers_netconf_rpc.j2", "r")
        nve_peers_netconf_rpc_reply = self.netconf_conn.get(("subtree", nve_peers_rpc.read())).data_xml

        result_dict = xmltodict.parse(nve_peers_netconf_rpc_reply)
        nve_peers_all = []
        nve_peers: list = result_dict["data"]["System"]["l2rib-items"]["inst-items"]["peers-items"]["peer-items"]["PeerId-list"]

        for nve_peer in nve_peers:
            nve_peer_intf = nve_peer["ifName"]
            nve_peer_ip = nve_peer["ip"]
            nve_peer_num_mac = nve_peer["numMac"]
            nve_peer_param = [nve_peer_intf, nve_peer_ip, nve_peer_num_mac]
            nve_peers_all.append(nve_peer_param)

        return nve_peers_all

    def get_vpc_info(self) -> list:
        """The method collects and processes information about vpc global parameters."""

        vpc_netconf_rpc = open("nc_get_templates/vpc_netconf_rpc.j2", "r")
        vpc_rpc_reply = self.netconf_conn.get(("subtree", vpc_netconf_rpc.read())).data_xml
        result_dict = xmltodict.parse(vpc_rpc_reply)

        vpc_oper_state = result_dict["data"]["System"]["vpc-items"]["operSt"]
        vpc_id = result_dict["data"]["System"]["vpc-items"]["inst-items"]["dom-items"]["id"]
        peer_keepalive_oper_status = result_dict["data"]["System"]["vpc-items"]["inst-items"]["dom-items"]["keepalive-items"]["operSt"]
        vpc_role_status = result_dict["data"]["System"]["vpc-items"]["inst-items"]["dom-items"]["summOperRole"]
        global_vpc_params = [vpc_id, vpc_oper_state, vpc_role_status, peer_keepalive_oper_status]

        return global_vpc_params

    def get_bgp_underlay_info(self) -> list:
        """The method collects and processes information about BGP underlay parameters."""

        bgp_underlay_netconf_rpc = open("nc_get_templates/bgp_underlay_netconf_rpc.j2", "r")
        bgp_underlay_netconf_rpc_reply = self.netconf_conn.get(("subtree", bgp_underlay_netconf_rpc.read())).data_xml

        result_dict = xmltodict.parse(bgp_underlay_netconf_rpc_reply)
        bgp_underlay_neighbors: list = result_dict["data"]["System"]["bgp-items"]["inst-items"]["dom-items"]["Dom-list"]["peerif-items"][
            "PeerIf-list"
        ]

        bgp_neighbors_params_list = []

        for bgp_underlay_neighbor in bgp_underlay_neighbors:
            bgp_neighbor_params = []
            neighbor_ipv6_address = bgp_underlay_neighbor["ent-items"]["PeerEntry-list"]["addr"]
            neighbor_src_intf = bgp_underlay_neighbor["ent-items"]["PeerEntry-list"]["connIf"]
            neighbor_oper_status = bgp_underlay_neighbor["ent-items"]["PeerEntry-list"]["operSt"]
            neighbor_admin_status = bgp_underlay_neighbor["adminSt"]
            neighbor_asn = bgp_underlay_neighbor["ent-items"]["PeerEntry-list"]["operAsn"]
            if int(neighbor_asn) > 131071:
                neighbor_asn = self.convert_asplain_to_asdot(int(neighbor_asn))

            bgp_afi = bgp_underlay_neighbor["ent-items"]["PeerEntry-list"]["af-items"]["PeerAfEntry-list"]["type"]
            bgp_accepted_paths = bgp_underlay_neighbor["ent-items"]["PeerEntry-list"]["af-items"]["PeerAfEntry-list"]["acceptedPaths"]
            neighbor_last_flap_ts = (
                (bgp_underlay_neighbor["ent-items"]["PeerEntry-list"]["lastFlapTs"]).replace("T", " ").strip("+00:00").split(".")[0]
            )

            neighbor_update_rcvd = bgp_underlay_neighbor["ent-items"]["PeerEntry-list"]["peerstats-items"]["updateRcvd"]
            neighbor_update_sent = bgp_underlay_neighbor["ent-items"]["PeerEntry-list"]["peerstats-items"]["updateSent"]
            bgp_neighbor_params = [
                neighbor_ipv6_address,
                neighbor_src_intf,
                neighbor_asn,
                bgp_afi,
                neighbor_admin_status,
                neighbor_oper_status,
                neighbor_update_rcvd,
                neighbor_update_sent,
                bgp_accepted_paths,
                neighbor_last_flap_ts,
            ]
            bgp_neighbors_params_list.append(bgp_neighbor_params)

        return bgp_neighbors_params_list

    def get_bgp_overlay_and_vrf_info(self) -> list:
        """The method collects and processes information about BGP overlay parameters."""

        bgp_netconf_rpc = open("nc_get_templates/bgp_overlay_netconf_rpc.j2", "r")
        bgp_netconf_rpc_reply = self.netconf_conn.get(("subtree", bgp_netconf_rpc.read())).data_xml

        result_dict = xmltodict.parse(bgp_netconf_rpc_reply)

        bgp_data_by_vrf = result_dict["data"]["System"]["bgp-items"]["inst-items"]["dom-items"]["Dom-list"]

        vrf_bgp_info_data = {}

        if isinstance(bgp_data_by_vrf, dict):
            vrf_name = bgp_data_by_vrf.get("name")
            bgp_peers_data = bgp_data_by_vrf.get("peer-items").get("Peer-list")
            if isinstance(bgp_peers_data, list):
                bgp_peers_params = []
                for bgp_peer_data in bgp_peers_data:
                    bgp_peer_asn = bgp_peer_data.get("ent-items").get("PeerEntry-list").get("operAsn")
                    if int(bgp_peer_asn) > 131071:
                        bgp_peer_asn = self.convert_asplain_to_asdot(int(bgp_peer_asn))

                    bgp_peer_ip_address = bgp_peer_data.get("addr")
                    bgp_peer_admin_status = bgp_peer_data.get("adminSt")
                    bgp_peer_afi = bgp_peer_data.get("ent-items").get("PeerEntry-list").get("af-items").get("PeerAfEntry-list").get("type")
                    bgp_accepted_paths = (
                        bgp_peer_data.get("ent-items").get("PeerEntry-list").get("af-items").get("PeerAfEntry-list").get("acceptedPaths")
                    )
                    bgp_prefix_sent = (
                        bgp_peer_data.get("ent-items").get("PeerEntry-list").get("af-items").get("PeerAfEntry-list").get("pfxSent")
                    )

                    bgp_oper_state = bgp_peer_data.get("ent-items").get("PeerEntry-list").get("operSt")
                    bgp_peer_last_flap = (
                        bgp_peer_data.get("ent-items")
                        .get("PeerEntry-list")
                        .get("lastFlapTs")
                        .replace("T", " ")
                        .strip("+00:00")
                        .split(".")[0]
                    )

                    bgp_peer_params = [
                        bgp_peer_ip_address,
                        bgp_peer_asn,
                        bgp_peer_afi,
                        bgp_peer_admin_status,
                        bgp_oper_state,
                        bgp_prefix_sent,
                        bgp_accepted_paths,
                        bgp_peer_last_flap,
                    ]
                    bgp_peers_params.append(bgp_peer_params)
            vrf_bgp_info_data[vrf_name] = bgp_peers_params
            return vrf_bgp_info_data

        else:
            for bgp_data_by_vrf in bgp_data_by_vrf:
                vrf_name = bgp_data_by_vrf.get("name")
                vrf_bgp_info_data[vrf_name] = []
                bgp_peers_data = bgp_data_by_vrf.get("peer-items").get("Peer-list")

                if isinstance(bgp_peers_data, list):
                    bgp_peers_params = []
                    for bgp_peer_data in bgp_peers_data:
                        bgp_peer_asn = bgp_peer_data.get("ent-items").get("PeerEntry-list").get("operAsn")
                        if int(bgp_peer_asn) > 131071:
                            bgp_peer_asn = self.convert_asplain_to_asdot(int(bgp_peer_asn))

                        bgp_peer_ip_address = bgp_peer_data.get("addr")
                        bgp_peer_admin_status = bgp_peer_data.get("adminSt")
                        bgp_peer_afi = (
                            bgp_peer_data.get("ent-items").get("PeerEntry-list").get("af-items").get("PeerAfEntry-list").get("type")
                        )
                        bgp_accepted_paths = (
                            bgp_peer_data.get("ent-items")
                            .get("PeerEntry-list")
                            .get("af-items")
                            .get("PeerAfEntry-list")
                            .get("acceptedPaths")
                        )
                        bgp_prefix_sent = (
                            bgp_peer_data.get("ent-items").get("PeerEntry-list").get("af-items").get("PeerAfEntry-list").get("pfxSent")
                        )
                        bgp_oper_state = bgp_peer_data.get("ent-items").get("PeerEntry-list").get("operSt")
                        # bgp_hello = bgp_peer_data.get("ent-items").get("PeerEntry-list").get("kaIntvl")
                        # bgp_hold = bgp_peer_data.get("ent-items").get("PeerEntry-list").get("holdIntvl")
                        bgp_peer_last_flap = (
                            (bgp_peer_data.get("ent-items").get("PeerEntry-list").get("lastFlapTs"))
                            .replace("T", " ")
                            .strip("+00:00")
                            .split(".")[0]
                        )

                        bgp_peer_params = [
                            bgp_peer_ip_address,
                            bgp_peer_asn,
                            bgp_peer_afi,
                            bgp_peer_admin_status,
                            bgp_oper_state,
                            bgp_prefix_sent,
                            bgp_accepted_paths,
                            bgp_peer_last_flap,
                        ]
                        bgp_peers_params.append(bgp_peer_params)
                    vrf_bgp_info_data[vrf_name] = bgp_peers_params
                else:
                    bgp_peer_asn = bgp_peers_data.get("ent-items").get("PeerEntry-list").get("operAsn")
                    if int(bgp_peer_asn) > 131071:
                        bgp_peer_asn = self.convert_asplain_to_asdot(int(bgp_peer_asn))

                    bgp_peer_ip_address = bgp_peers_data.get("addr")
                    bgp_peer_admin_status = bgp_peers_data.get("adminSt")
                    bgp_oper_state = bgp_peers_data.get("ent-items").get("PeerEntry-list").get("operSt")
                    bgp_peer_afi = bgp_peers_data.get("af-items").get("PeerAf-list").get("type")
                    if bgp_oper_state == "established":
                        bgp_prefix_sent = (
                            bgp_peers_data.get("ent-items").get("PeerEntry-list").get("af-items").get("PeerAfEntry-list").get("pfxSent")
                        )
                        bgp_accepted_paths = (
                            bgp_peers_data.get("ent-items")
                            .get("PeerEntry-list")
                            .get("af-items")
                            .get("PeerAfEntry-list")
                            .get("acceptedPaths")
                        )
                    else:
                        bgp_prefix_sent = str(0)
                        bgp_accepted_paths = str(0)

                    # bgp_hello = bgp_peers_data.get("ent-items").get("PeerEntry-list").get("kaIntvl")
                    # bgp_hold = bgp_peers_data.get("ent-items").get("PeerEntry-list").get("holdIntvl")
                    bgp_peer_last_flap = (
                        (bgp_peers_data.get("ent-items").get("PeerEntry-list").get("lastFlapTs"))
                        .replace("T", " ")
                        .strip("+00:00")
                        .split(".")[0]
                    )

                    vrf_bgp_info_data[vrf_name] = [
                        bgp_peer_ip_address,
                        bgp_peer_asn,
                        bgp_peer_afi,
                        bgp_peer_admin_status,
                        bgp_oper_state,
                        bgp_prefix_sent,
                        bgp_accepted_paths,
                        bgp_peer_last_flap,
                    ]

            return vrf_bgp_info_data


app = typer.Typer()


@app.command()
def get_net_dc_health_info(
    role: str = typer.Option(
        ...,
        "-r",
        "--role",
        prompt="Enter network device role",
        help="The role of network devices such as leaf or spine",
    ),
):
    """The function of receiving diagnostic information from data center network devices."""

    console = Console()

    progress_columns = (
        SpinnerColumn(),
        "[progress.description]{task.description}",
        BarColumn(),
        TaskProgressColumn(),
        "Elapsed:",
        TimeElapsedColumn(),
        "Remaining:",
        TimeRemainingColumn(),
    )

    if role == "leafs":
        total_items = 5
    elif role == "spines":
        total_items = 4

    # параметры для получения переменных из ansible
    ansible_inventory_src = "inventory.ini"
    loader = DataLoader()
    inventory = InventoryManager(loader=loader, sources=ansible_inventory_src)
    variable_manager = VariableManager(loader=DataLoader(), inventory=inventory)

    if role == "leafs":
        ansible_hosts = inventory.get_hosts(pattern="leafs")
    elif role == "spines":
        ansible_hosts = inventory.get_hosts(pattern="spines")

    hosts = {}
    for ansible_host in ansible_hosts:
        ansible_host_params = variable_manager.get_vars(host=inventory.get_host(str(ansible_host)))
        ansible_host_ip = ansible_host_params.get("ansible_host")
        hosts[str(ansible_host)] = ansible_host_ip

    bgp_underlay_result_data = {}
    bgp_overlay_and_vrf_result_data = {}
    vpc_result_data = {}
    nve_peers_result_data = {}
    nve_intf_result_data = {}

    for host_name, host_ip in hosts.items():
        with Progress(*progress_columns) as progress_bar:
            progress_bar_task1 = progress_bar.add_task(
                f"Сollecting diagnostic information from [green][bold]{host_name}[/green][/bold]", total=total_items
            )
            current_network_dev = NetworkDevice(host_name, "inventory.ini", ".vault_pass")
            current_network_dev_host_vars = current_network_dev.get_host_vars_values()

            username = current_network_dev_host_vars.get("ansible_user")
            password = current_network_dev_host_vars.get("ansible_become_password")
            netdev_netconf_conn = NetHealthChecker(host_ip, str(username), str(password), role)

            if role == "leafs" or role == "spines":
                bgp_underlay_info = netdev_netconf_conn.get_bgp_underlay_info()
                progress_bar.update(progress_bar_task1, advance=1)

                bgp_overlay_and_vrf_info = netdev_netconf_conn.get_bgp_overlay_and_vrf_info()
                progress_bar.update(progress_bar_task1, advance=1)

                nve_peers_info = netdev_netconf_conn.get_nve_peers()
                progress_bar.update(progress_bar_task1, advance=1)

                nve_intf_info = netdev_netconf_conn.get_nve_intf_info(role)
                progress_bar.update(progress_bar_task1, advance=1)

            if role == "leafs":
                vpc_info = netdev_netconf_conn.get_vpc_info()
                progress_bar.update(progress_bar_task1, advance=1)

            if "vpc_info" in locals():
                vpc_result_data[host_name] = vpc_info

            if "nve_intf_info" in locals():
                nve_intf_result_data[host_name] = nve_intf_info

            if "nve_peers_info" in locals():
                nve_peers_result_data[host_name] = nve_peers_info

            if "bgp_underlay_info" in locals():
                bgp_underlay_result_data[host_name] = bgp_underlay_info

            if "bgp_overlay_and_vrf_info" in locals():
                bgp_overlay_and_vrf_result_data[host_name] = bgp_overlay_and_vrf_info

    # Выводим в консоль информацию о VPC
    if "vpc_result_data" in locals():
        vpc_table_headers = ["vpc domain", "vpc oper state", "vpc role", "peer-keepalive oper state"]
        print()
        console.rule(f"[magenta][bold]VPC global params[/magenta][/bold]", style="dark_orange", align="left")
        rich_vpc_table_headers = ["name of the parameter", "value"]

        for host_hostname, vpc_info in vpc_result_data.items():
            # создаем rich-таблицу
            table = Table(box=box.HEAVY_EDGE, show_header=True, header_style="bold")

            # делаем заголовки у rich таблицы
            for name in rich_vpc_table_headers:
                table.add_column(name, justify="left")

            print("\n" + f"[green]{host_hostname}:[/green]")

            # наполняем rich таблицу данными
            for n, column in enumerate(vpc_table_headers):
                table.add_row(f"{column}", f"{vpc_info[n]}")
            print(table)

    # Выводим в консоль информацию о состоянии NVE-интерфейса
    if "nve_intf_result_data" in locals():
        if role == "leafs":
            nve_intf_headers = ["name", "status", "primary ip", "secondary ip", "mac address"]
        elif role == "spines":
            nve_intf_headers = ["name", "status", "primary ip", "mac address"]

        print()
        console.rule(f"[magenta][bold]NVE interface info[/magenta][/bold]", style="dark_orange", align="left")

        for host_hostname, nve_intf_info in nve_intf_result_data.items():
            print("\n" + f"[green]{host_hostname}:[/green]")
            table = Table(box=box.HEAVY_EDGE, show_header=True, header_style="bold")

            # делаем заголовки у rich таблицы
            for name in nve_intf_headers:
                table.add_column(name, justify="left")

            # наполняем rich таблицу данными
            table.add_row(*nve_intf_info)
            print(table)

    # Выводим в консоль информацию о nve peers
    if "nve_peers_result_data" in locals():
        nve_neighbors_headers = ["interface", "neighbor", "number of mac"]
        print()
        console.rule(f"[magenta][bold]NVE peers info[/magenta][/bold]", style="dark_orange", align="left")
        for host_hostname, nve_peers_info in nve_peers_result_data.items():
            print("\n" + f"[green]{host_hostname}:[/green]")
            table = Table(box=box.HEAVY_EDGE, show_header=True, header_style="bold")

            # делаем заголовки у rich таблицы
            for name in nve_neighbors_headers:
                table.add_column(name, justify="left")

            # наполняем rich таблицу данными
            for nve_peer_params in nve_peers_info:
                table.add_row(*nve_peer_params)
            print(table)

    # Выводим в консоль информацию о BGP Underlay
    if "bgp_underlay_result_data" in locals():
        bgp_underlay_headers = [
            "neighbor ip address",
            "src interface",
            "peer asn",
            "afi",
            "admin status",
            "oper status",
            "update rcvd",
            "update sent",
            "accepted paths",
            "last flap time",
        ]

        print()
        console.rule(
            f"[magenta][bold]BGP Underlay layer info[/magenta][/bold]",
            style="dark_orange",
            align="left",
        )
        for host_hostname, bgp_underlay_info in bgp_underlay_result_data.items():
            print("\n" + f"[green]{host_hostname}:[/green]")
            table = Table(box=box.HEAVY_EDGE, show_header=True, header_style="bold")

            # делаем заголовки у rich таблицы
            for name in bgp_underlay_headers:
                table.add_column(name, justify="left")

            # наполняем rich таблицу данными
            for bgp_underlay_neighbor_info in bgp_underlay_info:
                table.add_row(*bgp_underlay_neighbor_info)
            print(table)

    # Выводим в консоль информацию о bgp overlay и bgp в других vrf
    if "bgp_overlay_and_vrf_result_data" in locals():
        bgp_overlay_and_other_headers = [
            "neighbor ip address",
            "peer asn",
            "afi",
            "admin status",
            "oper status",
            "prefix sent",
            "accepted paths",
            "last flap time",
        ]
        print()
        console.rule(f"[magenta][bold]BGP Overlay layer info[/magenta][/bold]", style="dark_orange", align="left")
        for host_hostname, bgp_info in bgp_overlay_and_vrf_result_data.items():
            print("\n" + f"[green]{host_hostname}:[/green]")

            for vrf_name, bgp_vrf_data in bgp_info.items():
                if vrf_name == "default":
                    table = Table(box=box.HEAVY_EDGE, show_header=True, header_style="bold")

                    # делаем заголовки у rich таблицы
                    for name in bgp_overlay_and_other_headers:
                        table.add_column(name, justify="left")

                    # наполняем rich таблицу данными
                    for bgp_data in bgp_vrf_data:
                        if bgp_data[2] == "l2vpn-evpn":
                            table.add_row(*bgp_data)
                    print(table)

        # информация о BGP сессиях в других VRF
        print()
        console.rule(f"[magenta][bold]BGP session info in other vrfs [/magenta][/bold]", style="dark_orange", align="left")
        for host_hostname, bgp_info in bgp_overlay_and_vrf_result_data.items():
            print("\n" + f"[green]{host_hostname}:[/green]")

            for vrf_name, bgp_vrf_data in bgp_info.items():
                if vrf_name != "default":
                    print("\n" + f"vrf [blue]{vrf_name}:[/blue]")
                    table = Table(box=box.HEAVY_EDGE, show_header=True, header_style="bold")

                    # делаем заголовки у rich таблицы
                    for name in bgp_overlay_and_other_headers:
                        table.add_column(name, justify="left")

                    # наполняем rich таблицу данными
                    table.add_row(*bgp_vrf_data)
                    print(table)

        if role == "spines":
            for host_hostname, bgp_info in bgp_overlay_and_vrf_result_data.items():
                print("\n" + f"[green]{host_hostname}:[/green]")
                for vrf_name, bgp_vrf_data in bgp_info.items():
                    if vrf_name == "default":
                        for bgp_data in bgp_vrf_data:
                            if bgp_data[2] == "l2vpn-evpn":
                                table_bgp_evpn_afi = Table(box=box.HEAVY_EDGE, show_header=True, header_style="bold")

                                # делаем заголовки у rich таблицы
                                for name in bgp_overlay_and_other_headers:
                                    table_bgp_evpn_afi.add_column(name, justify="left")

                                # наполняем rich таблицу данными
                                for bgp_data in bgp_vrf_data:
                                    if bgp_data[2] == "l2vpn-evpn":
                                        table_bgp_evpn_afi.add_row(*bgp_data)

                            if bgp_data[2] == "ipv4-ucast":
                                table_bgp_ipv4_afi = Table(box=box.HEAVY_EDGE, show_header=True, header_style="bold")

                                # делаем заголовки у rich таблицы
                                for name in bgp_overlay_and_other_headers:
                                    table_bgp_ipv4_afi.add_column(name, justify="left")

                                # наполняем rich таблицу данными
                                for bgp_data in bgp_vrf_data:
                                    if bgp_data[2] == "ipv4-ucast":
                                        table_bgp_ipv4_afi.add_row(*bgp_data)
                        print()
                        console.rule(f"[magenta][bold]BGP Overlay layer info[/magenta][/bold]", style="dark_orange", align="left")
                        print(table_bgp_evpn_afi)

                        print()
                        console.rule(f"[magenta][bold]BGP IPv4 layer info[/magenta][/bold]", style="dark_orange", align="left")
                        print(table_bgp_ipv4_afi)


if __name__ == "__main__":
    app()
