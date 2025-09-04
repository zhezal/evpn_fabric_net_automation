"""A class for getting ansible host_vars variables for a specific network device."""

__author__ = "ZHEZLYAEV Aleksandr"

# -*- coding: utf-8 -*-

from ansible import constants as C
from ansible.cli import CLI
from ansible.inventory.manager import InventoryManager
from ansible.parsing.dataloader import DataLoader
from ansible.utils.display import Display
from ansible.vars.manager import VariableManager


class ExceptionNetworkDevice(Exception):
    """General exception NetworkDev class."""


class ExceptionGetHostVars(ExceptionNetworkDevice):
    """Exception class for getting ansible network device host_vars values."""

    def __init__(self, *args):
        self.message = args[0] if args else "Undefined error."

    def __str__(self):
        return f"Error: {self.message}"


class NetworkDevice:
    """A class describing a network device."""

    def __init__(self, netdev_hostname: str, inventory_path: str, vault_password_file: str) -> None:
        """Base __init__ method."""

        self.netdev_hostname = netdev_hostname

        # Suppress Ansible's default display output if desired
        display = Display()
        display.verbosity = 0

        # Initialize DataLoader to handle file loading and decryption
        loader = DataLoader()

        # Add vault secret to loader
        secret = CLI.setup_vault_secrets(loader=loader, vault_ids=C.DEFAULT_VAULT_IDENTITY_LIST, vault_password_files=[vault_password_file])
        loader.set_vault_secrets(secret)

        # Initialize InventoryManager
        self.inventory = InventoryManager(loader=loader, sources=inventory_path)

        # Initialize VariableManager
        self.variable_manager = VariableManager(loader=loader, inventory=self.inventory)

    def get_host_vars_values(self) -> dict:
        """The method gets all the ansible host_vars variables."""

        if self.inventory.get_host(self.netdev_hostname):
            host_vars = self.variable_manager.get_vars(host=self.inventory.get_host(self.netdev_hostname))
            return host_vars
        else:
            raise ExceptionGetHostVars(f"Network host '{self.host_name}' not found in inventory.")
