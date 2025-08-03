"""A class for creating hots_vars ansible variables for a specific network devices."""

__author__ = "ZHEZLYAEV Aleksandr"

# -*- coding: utf-8 -*-

import ipaddress
import os

import yaml
from ansible.inventory.manager import InventoryManager
from ansible.parsing.dataloader import DataLoader
from ansible.vars.manager import VariableManager


class ExceptionHostVars(Exception):
    """General exception class for netdev host_vars."""


class ExceptionGenerateHostVars(ExceptionHostVars):
    """Exception class for generating netdev host_vars."""

    def __init__(self, *args):
        self.message = args[0] if args else "Undefined error."

    def __str__(self):
        return f"Error: {self.message}"


class HostVars:
    """The base class for generating ansible host_vars variables of a specific network device of a network evpn fabric."""

    def __init__(self, ansible_inventory_src: str, vrf_data: str) -> None:
        """The basic method of initializing an instance of a class."""

        self.ansible_inventory_src = ansible_inventory_src
        self.vrf_data = vrf_data
        self.loader = DataLoader()
        self.inventory = InventoryManager(loader=self.loader, sources=self.ansible_inventory_src)
        self.vm = VariableManager(loader=self.loader, inventory=self.inventory)

    def __repr__(self):
        return f"{self.__class__}"

    def __str__(self):
        return f"{self.__class__.__name__}"

    @staticmethod
    def create_host_vars_dir() -> None:
        """Creates a folder for configurations if there is none."""
        host_vars_dir = "host_vars"
        if not os.path.exists(host_vars_dir):
            os.makedirs(host_vars_dir)

    def create_fw_conn_vars(self, id, role) -> dict:
        """The method creates variables for network connectivity parameters between border-leaf switches and firewalls."""

        fw_uplink_prefixlen = "/28"

        # забираем список vrf для которых нужны аплинки с fw
        with open(self.vrf_data, "r") as f:
            vrfs: dict = yaml.safe_load(f)

        fw_connections = {}

        for vrf in vrfs.get("vrfs"):
            if vrf.get("connected_to_fw"):
                vrf_name = vrf.get("name")
                fw_connections[vrf_name] = {}

                fw_uplinks_network = ipaddress.ip_network(vrf.get("connected_to_fw").get("uplinks_network"))
                fw_vip_address = fw_uplinks_network[1]
                bgp_asn_base_part, bgp_asn_extended_part = (vrf.get("connected_to_fw").get("bgp_asn_block")).split(".")

                if role == "leafs":
                    leaf_to_fw_address = fw_uplinks_network[3 + id]
                    bgp_local_as = bgp_asn_base_part + "." + str(int(bgp_asn_extended_part) + 1)

                    vrf_fw_connection = {
                        "vrf_name": vrf_name,
                        "vlan_id": vrf.get("connected_to_fw").get("src_svi_vlan_id"),
                        "fw_vip_address": str(fw_vip_address) + fw_uplink_prefixlen,
                        "leaf_to_fw_address": str(leaf_to_fw_address) + fw_uplink_prefixlen,
                        "bgp_local_as": bgp_local_as,
                        "bgp_fw_as": vrf.get("connected_to_fw").get("bgp_asn_block"),
                    }
                    fw_connections[vrf_name].update(vrf_fw_connection)

                elif role == "firewalls":
                    leaf_bgp_local_as = bgp_asn_base_part + "." + str(int(bgp_asn_extended_part) + 1)

                    if id != 1:
                        primary_leaf_ipaddress = fw_uplinks_network[4 + id]
                        secondary_leaf_ipaddress = fw_uplinks_network[5 + id]
                        
                    else:
                        primary_leaf_ipaddress = fw_uplinks_network[4]
                        secondary_leaf_ipaddress = fw_uplinks_network[5]

                    vrf_fw_connection = {
                        "vrf_name": vrf_name,
                        "vlan_id": vrf.get("connected_to_fw").get("src_svi_vlan_id"),
                        "fw_vip_address": str(fw_vip_address) + fw_uplink_prefixlen,
                        "primary_leaf_ipaddress": str(primary_leaf_ipaddress),
                        "secondary_leaf_ipaddress": str(secondary_leaf_ipaddress),
                        "leaf_bgp_local_as": leaf_bgp_local_as,
                        "bgp_fw_as": vrf.get("connected_to_fw").get("bgp_asn_block"),
                        "bgp_community": {
                            "dc1": vrf.get("bgp_community").get("dc1"),
                            "dc2": vrf.get("bgp_community").get("dc2")},
                        }

                    fw_connections[vrf_name].update(vrf_fw_connection)

        return fw_connections

    def create_host_vars(self, net_role: str) -> None:
        """Method for creating ansible host_vars variables for a leaf network devices."""

        self.net_role = net_role

        # Забираем все хосты, которые относятся к конкретной роле
        hosts = self.inventory.get_hosts(pattern=self.net_role)

        for position, host in enumerate(hosts):
            id = position + 1
            host_vars = self.vm.get_vars(host=host)
            mgmt_ip = host_vars.get("ansible_host")

            if net_role == "leafs":
                loopback_pip_network = ipaddress.ip_network(host_vars["loopbacks"]["pip"].get("network"))

                # генерируем vpc domain peer-keepalive ipv4-address для каждого leaf-коммутатора
                vpc_domain_p2p_network = ipaddress.ip_network(host_vars["vpc"]["peer_keepalive_link"].get("network"))

                # генерируем адреса Lo0 и Lo1 интерфейсов, +2 потому что первые 2 адреса заняты под spine
                loopback_pip_address = loopback_pip_network[id] + 2
                loopback_anycast_network = ipaddress.ip_network(host_vars["loopbacks"]["anycast"].get("network"))

                if id % 2 != 0:
                    # часть кода, которая формирует необходимые переменные для параметров vpc домена primary коммутатора
                    our_vpc_domain_peer_keepalive_ipv4_address = (
                        str(vpc_domain_p2p_network[0]) + "/" + str(vpc_domain_p2p_network.prefixlen)
                    )
                    peer_vpc_domain_peer_keepalive_ipv4_address = (
                        str(vpc_domain_p2p_network[-1]) + "/" + str(vpc_domain_p2p_network.prefixlen)
                    )
                    vpc_role = "primary"
                    vpc_domain_id = int((id + 1) / 2)
                    vpc_role_priority = 10
                    loopback_anycast_address = loopback_anycast_network[int((id + 1) / 2)]
                else:
                    # часть кода, которая формирует необходимые переменные для параметров vpc домена secondary коммутатора
                    our_vpc_domain_peer_keepalive_ipv4_address = (
                        str(vpc_domain_p2p_network[-1]) + "/" + str(vpc_domain_p2p_network.prefixlen)
                    )
                    peer_vpc_domain_peer_keepalive_ipv4_address = (
                        str(vpc_domain_p2p_network[0]) + "/" + str(vpc_domain_p2p_network.prefixlen)
                    )

                    vpc_role = "secondary"
                    vpc_domain_id = int(id / 2)
                    vpc_role_priority = 20
                    loopback_anycast_address = loopback_anycast_network[int(id / 2)]

                current_netdev_host_vars: dict = {
                    "vpc_current_leaf": {
                        "peer_keepalive_link": {
                            "our_ipv4_address": our_vpc_domain_peer_keepalive_ipv4_address,
                            "neighbor_ipv4_address": peer_vpc_domain_peer_keepalive_ipv4_address,
                        },
                        "vpc_role": vpc_role,
                        "vpc_domain_id": vpc_domain_id,
                        "vpc_role_priority": vpc_role_priority,
                    },
                    "current_netdev_loopbacks": {
                        "anycast": {
                            "address": str(loopback_anycast_address) + "/32",
                            "tag": host_vars["loopbacks"]["anycast"].get("tag"),
                            "index": 1,
                        },
                        "pip": {
                            "address": str(loopback_pip_address) + "/32",
                            "tag": host_vars["loopbacks"]["pip"].get("tag"),
                            "index": 0,
                        },
                    },
                }

                # Определяем leaf-коммутаторы, к которым подключены фаерволы
                firewalls_data = host_vars.get("firewalls")
                for firewall_name, firewall_data in firewalls_data.items():
                    fw_network_neighbors = firewall_data.get("fw_network_neighbors")
                    if str(host) in fw_network_neighbors:
                        fw_connection_data: dict = self.create_fw_conn_vars(id=id, role=net_role)
                        fw_data = {str(firewall_name): fw_connection_data}
                        current_netdev_host_vars.update({"fw_connection": fw_data})

            elif net_role == "spines":
                loopback_pip_network = ipaddress.ip_network(host_vars["loopbacks"]["pip"].get("network"))
                loopback_pip_second_network = ipaddress.ip_network(host_vars["loopbacks"]["pip_second"].get("network"))

                loopback_pip_address = loopback_pip_network[id]
                loopback_pip_second_address = loopback_pip_second_network[id]

                loopback_multisite_network = ipaddress.ip_network(host_vars["loopbacks"]["multisite_anycast"].get("network"))
                loopback_multisite_address = loopback_multisite_network[1]

                if id == 1:
                    uplink_intfaces_to_core_lst: list = host_vars["uplink_interfaces_to_core"]["interfaces"]["spine1_to_core"]
                if id == 2:
                    uplink_intfaces_to_core_lst: list = host_vars["uplink_interfaces_to_core"]["interfaces"]["spine2_to_core"]

                uplink_interfaces_to_core_result = []

                for intf_to_core in uplink_intfaces_to_core_lst:
                    intf_name = intf_to_core["type"] + intf_to_core["index"]
                    ipv4_address_to_core = ipaddress.ip_network(intf_to_core["network"])[-2]
                    ipv4_address_of_core = ipaddress.ip_network(intf_to_core["network"])[1]
                    intf_description = str(intf_to_core["description"])
                    peer_bgp_asn = intf_to_core["bgp"]["neighbor_as"]
                    uplink_interfaces_to_core_result.append(
                        {
                            "intf": intf_name,
                            "ipv4_address": str(ipv4_address_to_core) + "/" + intf_to_core["network"].split("/")[1],
                            "description": intf_description,
                            "peer_ipv4_address": str(ipv4_address_of_core) + "/" + intf_to_core["network"].split("/")[1],
                            "peer_bgp_asn": peer_bgp_asn,
                        }
                    )

                current_netdev_host_vars: dict = {
                    "current_netdev_loopbacks": {
                        "pip": {
                            "address": str(loopback_pip_address) + "/32",
                            "tag": host_vars["loopbacks"]["pip"].get("tag"),
                            "index": 0,
                        },
                        "pip_second": {
                            "address": str(loopback_pip_second_address) + "/32",
                            "tag": host_vars["loopbacks"]["pip_second"].get("tag"),
                            "index": 1,
                        },
                        "multisite_anycast": {
                            "address": str(loopback_multisite_address) + "/32",
                            "tag": host_vars["loopbacks"]["multisite_anycast"].get("tag"),
                            "index": 100,
                        },
                    },
                    "uplinks_to_core": uplink_interfaces_to_core_result,
                }

            elif net_role == "firewalls":
                mgmt_ip = host_vars.get("ansible_host")
                current_netdev_host_vars = {}
                fw_connection: dict = self.create_fw_conn_vars(id=id, role=net_role)
                current_netdev_host_vars.update({"fw_conn_to_leafs": fw_connection})

            else:
                raise ExceptionGenerateHostVars(f"Error generating host_vars for {self.net_role} group.")

            # создаем финальный словарь, который будет преобразован в host_vars переменные YAML-формата
            current_netdev_host_vars_final: dict = {
                "mgmt_ip": mgmt_ip,
                "id": id,
            }
            current_netdev_host_vars_final.update(current_netdev_host_vars)

            self.create_host_vars_dir()
            with open(f"host_vars/{host}.yml", "w") as f:
                yaml.dump(current_netdev_host_vars_final, f)


if __name__ == "__main__":
    project_host_vars = HostVars(ansible_inventory_src="inventory.ini", vrf_data="net_vars/vrfs.yaml")
    project_host_vars.create_host_vars("leafs")
    project_host_vars.create_host_vars("spines")
    project_host_vars.create_host_vars("firewalls")
