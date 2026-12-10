import json
from pathlib import Path
from copy import deepcopy


REGISTRY_PATH = Path(__file__).resolve().parent / "fpga_devices.json"


class DeviceRegistry:

    def __init__(self):
        self.registry = self.load_registry()

    def load_registry(self):

        if not REGISTRY_PATH.is_file():
            raise FileNotFoundError(
                f"FPGA device registry not found: {REGISTRY_PATH}"
            )

        with open(REGISTRY_PATH, "r", encoding="utf-8") as file:
            registry = json.load(file)

        return registry

    def get_families(self):

        return list(self.registry.keys())

    def get_family_info(self, family):

        if family not in self.registry:
            raise ValueError(f"Unsupported FPGA family: {family}")

        return deepcopy(self.registry[family])

    def get_devices(self, family):

        family_info = self.get_family_info(family)

        return list(family_info["devices"].keys())

    def get_device_info(self, family, device):

        family_info = self.get_family_info(family)

        if device not in family_info["devices"]:
            raise ValueError(
                f"Unsupported device '{device}' in family '{family}'"
            )

        return deepcopy(family_info["devices"][device])

    def get_toolchain(self, family):

        family_info = self.get_family_info(family)

        return deepcopy(family_info["toolchain"])

    def get_device_profile(self, family, device):

        family_info = self.get_family_info(family)
        device_info = self.get_device_info(family, device)

        return {
            "manufacturer": family_info["manufacturer"],
            "family": family,
            "family_display_name": family_info["display_name"],
            "device": device,
            "toolchain": self.get_toolchain(family),
            "capabilities": device_info
        }

    def is_validated(self, family, device):

        device_info = self.get_device_info(family, device)

        return device_info.get("validated", False)

    def get_total_devices(self):

        return sum(
            len(family["devices"])
            for family in self.registry.values()
        )


if __name__ == "__main__":

    registry = DeviceRegistry()

    print("=" * 50)
    print("FPGA DEVICE REGISTRY")
    print("=" * 50)

    print("\nAvailable FPGA families:")

    for family in registry.get_families():

        print(f"\nFamily: {family}")

        for device in registry.get_devices(family):

            info = registry.get_device_info(family, device)

            print(
                f"  {device} | "
                f"DSP: {info['dsp_supported']} | "
                f"BRAM: {info['bram_supported']} | "
                f"Validated: {info['validated']}"
            )

    print(f"\nTotal FPGA families: {len(registry.get_families())}")
    print(f"Total FPGA devices: {registry.get_total_devices()}")

    print("\n--- SAMPLE DEVICE PROFILE ---")

    profile = registry.get_device_profile(
        "ECP5",
        "LFE5U-45F"
    )

    print(json.dumps(profile, indent=4))

    print("\nDevice registry loaded successfully.")