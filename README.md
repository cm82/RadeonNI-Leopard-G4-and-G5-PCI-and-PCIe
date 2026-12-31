# RadeonNI-Leopard-G4-and-G5-PCI-and-PCIe
This is a fully compiled more recent fork of the RadeonNI driver targeting the Radeon HD 7570, Turks, & Terascale 2 cards for Mac OS X Leopard thru Snow Leopard. Graphical Hardware Acceleration has been tested on a Power Mac G4 MDD with the hardware modifications needed to overcome the 25-Watt PCI limit. This driver is compiled to work on a G4 and G5.

Keep in mind:
- PCIe x8 slot limitation still carries over from the Tiger RadeonNI driver.
- If you're gonna do the PCI Power mod, driver is currently only compiled to work with slot 2. Please review materials carefully as I am not responsible for damage caused to your computer.
- Incorrect slot = black screen. Correct slot = starts up fast.
- Safe mode AND removing the GPU stops the Kext from loading if there are Kernel Panics.
- Same White menu bugs carried over from Tiger Radeon NI driver.
- If you use this over a PCI to PCIe adapter on any G4 or AGP G5 Power Mac, the UniNorth or CPC925 chipsets are sharing PCI bus bandwidth with other devices like USB, Firewire, etc; so you won't get the same performance as a Beige G3 with a dedicated PCI video bus slot.
- From my observations, PowerPC Macs don’t like having a PowerPC Mac ROM GPU + PC vBIOS GPU in at the same time. it will just leave the HD 7570 hanging on a grey screen after logging in, the rest of the machine running. You kind of have to pick between the PowerPC GPU or 7570, but not both. Perhaps this is also a reflection of the hardware configuration, and not necessarily all PowerPC Macs with such an arrangement.

- Installer is open to loading on Tiger but untested. Also open to loading on PowerPC Mountain Lion as well. Compiled fully for ppc32 and ppc64.

(Example of hardware modification included)

Compatibility
Architecture: PPC (Carbonized)
PowerPC G4 or PowerPC G5
Mac OS X 10.5.8 Leopard
Mac OS X 10.5.9 Sorbet Leopard
Mac OS X 10.6.x Snow Leopard
PCIe x8 Slots Only
PCI Slot-2 Only, if using PCI to PCIe mod. (Further development must be done for it to work in more PCI slots, and Beige Macs with a dedicated Video bus.)
