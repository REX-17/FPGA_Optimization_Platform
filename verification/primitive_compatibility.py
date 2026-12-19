"""Conservative zero-delay adapters for simple nextpnr routed primitives.

Never modifies the preserved implementation JSON or installed libraries.
"""
from copy import deepcopy

MODELS = {
    'FPGA_COMPAT_INPUT': '''module FPGA_COMPAT_INPUT(inout B, output O);
assign O = B;
endmodule
''',
    'FPGA_COMPAT_OUTPUT': '''module FPGA_COMPAT_OUTPUT(inout B, input I);
assign B = I;
endmodule
''',
    'FPGA_COMPAT_SB_OUTPUT': '''module FPGA_COMPAT_SB_OUTPUT(inout PACKAGE_PIN, input D_OUT_0);
assign PACKAGE_PIN = D_OUT_0;
endmodule
''',
}


def binary_value(value):
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value and set(value) <= {'0', '1'}:
        return int(value, 2)
    return None


def exact_ports(cell, names):
    connections = {name: bits for name, bits in cell.get('connections', {}).items() if bits}
    return (set(connections) == set(names)
            and all(len(bits) == 1 for bits in connections.values()))


def adapt_routed_netlist(netlist, family):
    adapted = deepcopy(netlist)
    changes = []
    models = {}
    for module_name, module in adapted.get('modules', {}).items():
        for name, cell in module.get('cells', {}).items():
            kind = cell.get('type')
            p = cell.get('parameters', {})
            replacement = None
            rule = None
            if family == 'ECP5' and kind == 'TRELLIS_IO' and (
                'DATAMUX_MDDR' in p or 'DATAMUX_ODDR' in p
            ):
                if (set(p) == {'DIR', 'DATAMUX_MDDR', 'DATAMUX_ODDR'}
                    and p['DATAMUX_MDDR'] == p['DATAMUX_ODDR'] == 'PADDO'):
                    if p['DIR'] == 'INPUT' and exact_ports(cell, {'B', 'O'}):
                        replacement = 'FPGA_COMPAT_INPUT'
                    elif p['DIR'] == 'OUTPUT' and exact_ports(cell, {'B', 'I'}):
                        replacement = 'FPGA_COMPAT_OUTPUT'
                if replacement is None:
                    raise ValueError(f'Unsupported routed TRELLIS_IO configuration: {name}')
                rule = 'ECP5 simple PADDO I/O'
            elif family == 'ECP5' and kind == 'TRELLIS_FF' and 'SD' in p:
                expected = {'CEMUX': '1', 'CLKMUX': 'CLK', 'GSR': 'DISABLED',
                            'LSRMUX': 'LSR', 'REGSET': 'RESET', 'SRMODE': 'LSR_OVER_CE'}
                if (set(p) != set(expected) | {'SD'}
                    or any(p[k] != (v + ' ' if k == 'CEMUX' else v) and p[k] != v for k, v in expected.items())
                    or p['SD'] not in ('1 ', '1')
                    or not exact_ports(cell, {'CLK', 'DI', 'LSR', 'Q'})):
                    raise ValueError(f'Unsupported routed TRELLIS_FF SD configuration: {name}')
                del p['SD']
                rule = 'ECP5 direct DI flip-flop; omit unsupported SD=1 in simulation copy'
            elif family == 'iCE40' and kind == 'SB_IO' and binary_value(p.get('PIN_TYPE')) == 25:
                if (set(p) == {'IO_STANDARD', 'NEG_TRIGGER', 'PIN_TYPE', 'PULLUP'}
                    and p['IO_STANDARD'] == 'SB_LVCMOS'
                    and binary_value(p['NEG_TRIGGER']) == 0
                    and binary_value(p['PULLUP']) == 0
                    and exact_ports(cell, {'PACKAGE_PIN', 'D_OUT_0'})):
                    replacement = 'FPGA_COMPAT_SB_OUTPUT'
                    rule = 'iCE40 PIN_TYPE=25 simple continuous output'
                # Other modes retain the original vendor model.
            if replacement:
                if replacement in adapted['modules']:
                    raise ValueError(f'Compatibility module name collision: {replacement}')
                cell['type'] = replacement
                cell['parameters'] = {}
                cell['connections'] = {k: v for k, v in cell['connections'].items() if v}
                cell['port_directions'] = {k: v for k, v in cell.get('port_directions', {}).items() if k in cell['connections']}
                models[replacement] = MODELS[replacement]
            if rule:
                changes.append({'module': module_name, 'cell': name,
                                'original_primitive': kind, 'simulation_primitive': replacement or kind,
                                'rule': rule})
    return adapted, models, changes
