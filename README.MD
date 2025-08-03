СI/CD для раскатки/изменения конфигурации EVPN VXLAN фабрики

Исходные данные для EVPN-фабрики
- BGP AS ```65101```
- MGMT NETWORK
```
dc1-spine-01   192.168.100.101/24
dc1-spine-02   192.168.100.102/24
dc1-leaf-01    192.168.100.103/24
dc1-leaf-02    192.168.100.104/24
dc1-leaf-03    192.168.100.105/24
dc1-leaf-04    192.168.100.106/24
```

- VPC PEER-KEEPALIVE NETWORK - 
```192.168.0.0/31```
- PIP LOOPBACK NETWORK - 
```198.18.101.0/24```
- ANYCAST LOOPBACK NETWORK - 
```198.18.102.0/24```
- MULTISITE LOOPBACK SECONDARY NETWORK - 
```198.18.111.0/24```
- MULTISITE LOOPBACK ANYCAST NETWORK - 
```198.18.112.0/24```
- UPLINKS TO DCI - 
```172.31.150.0/24```
- UPLINKS BETWEEN THE LEAFS AND THE SPINES - 
```IPv6 link-local (RFC 5549 - Advertising IPv4 Network Layer Reachability Information with an IPv6 Next Hop)```

#### Файлы и данные:

###### Описания устройств EVPN-фабрики:
- ```inventory.ini``` - файл, в котором описаны все сетевые устройства/группы устройств EVPN-фабрики
- ```group_vars/evpn_fabric.yml``` - файл, в котором описаны общие параметры для LEAF/SPINE коммутаторов EVPN-фабрики
- ```group_vars/leafs.yml``` - файл, в котором описаны параметры для LEAF коммутаторов EVPN-фабрики
- ```group_vars/spines.yml``` - файл, в котором описаны параметры для SPINE коммутаторов EVPN-фабрики

###### Описания сетевых сегментов EVPN-фабрики:
- ```net_vars/vrfs.yaml``` - файл, в котором описаны все параметры, необходимые для автоматической раскатки конфигураций VRF (routing-instances) на EVPN-фабрике

Пример описания VRF:
```
vrfs:
  - name: PROD                           # имя vrf
    description: VRF PROD                # описание vrf
    connected_to_fw:                     # словарь, который описывает стык в данном vrf с firewalls
      uplinks_network: 172.31.101.0/28   # стыковая сеть с firewalls (адреса назначаются автоматически). Минимальная маска выделяемой сети - /28
      bgp_asn_block: "65101.10"          # блок BGP ASN для стыка border-leaf-коммутаторов c firealls (BGP AS назначаются автоматически)
      src_svi_vlan_id: 11                # svi source для BGP стыка между leaf и firewall
    bgp_community: 
      dc1: "65101:10"                    # BGP community для маршрутов dc1
      dc2: "65102:10"                    # BGP community для маршрутов dc2
    rd: auto                             # route distinguisher 
    vxlan:                               # параметры vxlan
      l3_vni_id: 100101                  # ID для L3 VXLAN VNI
      l3_vni_svi: 3101                   # SVI ID для L3 VXLAN VNI
    afi:                                 # BGP Address Family Identifier
      ipv4_unicast:                      
        ipv4:                            # словарь с route target для IPv4 Unicast AFI
          rt_import: auto                # import route target
          rt_export: auto                # export route target
        evpn:                            # словарь с route target для EVPN Unicast AFI
          rt_import: auto                # import route target
          rt_export: auto                # export route target
```

- ```net_vars/network_objects.yaml``` - файл, в котором описаны все параметры серверных/пользовательских L2/L3 сегментов

Пример описания сетевого сегмента с L3 SVI и EVPN anycast_gateway:

```
- vlan:
    id: 111                                  # vlan id
    name: vlan_111_vrf_PROD                  # vlan name
  vxlan:                                     # параметры VXLAN для данного сегмента
    rd: auto                                 # route distinguisher 
    rt_export: auto                          # route target для экспорта маршрутов
    rt_import: auto                          # route target для импорта маршрутов
    vn_segment: 100111                       # VXLAN VNI ID
    multisite: true                          # Растягивать ли данный VXLAN через EVPN Multisite (true/false)
  svi:                                       # параметры SVI
    vrf: PROD                                # VRF, в котором находится SVI
    description: SVI111 *** VRF PROD         # SVI description
    network: 192.168.111.0/24                # сеть SVI
    gateway_ipv4_address: 192.168.111.1/24   # адрес шлюза сети
    mtu: 9216                                # SVI MTU
    anycast_gateway: true                    # является ли данный svi anycast_gateway (true/false)
```
Пример описания простого растянутого L2 сегмента без шлюза (без SVI)
```
- vlan:
    id: 55                                   # vlan id
    name: stretched_l2                       # vlan name
  vxlan:                                     # параметры VXLAN для данного сегмента
    rd: auto                                 # route distinguisher
    rt_export: auto                          # route target для экспорта маршрутов
    rt_import: auto                          # route target для импорта маршрутов
    vn_segment: 100673                       # VXLAN VNI ID
    multisite: true                          # Растягивать ли данный VXLAN через EVPN Multisite (true/false)
```