// Aether Card Manager, GPL-3.0-or-later.
// The modem's port on a Mac or on Linux: the USB serial devices in /dev, whether the chosen one is there, and whether
// this account may open it. On Linux that takes membership of the device's group (dialout on most systems): the
// player is told the one command and that they must log out and in; the Card Manager never runs it. Fake devices.
using VibeMenuCardManager.Core.Online.Setup;

namespace VibeMenuCardManager.Tests.Online.Setup;

public class UnixPortsTests
{
    static readonly string[] Dev =
    [
        "/dev/ttyUSB1", "/dev/ttyACM0", "/dev/ttyS0", "/dev/tty", "/dev/null", "/dev/cu.usbmodem14101", "/dev/tty.usbmodem14101",
        "/dev/cu.Bluetooth-Incoming-Port", "/dev/cu.usbserial-A50285BI", "/dev/ttyACM10",
    ];

    static UnixPorts Ports(LocalOs os, Func<string, bool>? usable = null, Func<string, string?>? group = null) =>
        new(os, () => Dev, Dev.Contains, usable ?? (_ => true), group ?? (_ => "dialout"), "sam");

    [Fact]
    public void Linux_lists_its_USB_modems_and_serial_adapters_only()
    {
        Assert.Equal(["/dev/ttyACM0", "/dev/ttyACM10", "/dev/ttyUSB1"], Ports(LocalOs.Linux).Names());
    }

    [Fact]
    public void A_Mac_lists_the_calling_side_of_its_USB_modems_and_serial_adapters_only()
    {
        Assert.Equal(["/dev/cu.usbmodem14101", "/dev/cu.usbserial-A50285BI"], Ports(LocalOs.Mac).Names());
    }

    [Fact]
    public void The_modem_is_found_only_when_there_is_exactly_one_candidate()
    {
        Assert.Null(Ports(LocalOs.Linux).DetectModem());
        Assert.Equal("/dev/ttyACM0", new UnixPorts(LocalOs.Linux, () => ["/dev/ttyACM0", "/dev/null"], _ => true, _ => true, _ => null, "sam").DetectModem());
    }

    [Fact]
    public void A_port_is_missing_denied_or_free_and_is_never_opened_to_find_out()
    {
        var p = Ports(LocalOs.Linux, usable: d => d != "/dev/ttyACM0");
        Assert.Equal(PortState.Missing, p.Check("/dev/ttyACM5"));
        Assert.Equal(PortState.Denied, p.Check("/dev/ttyACM0"));
        Assert.Equal(PortState.Free, p.Check("/dev/ttyUSB1"));
        Assert.Equal(PortState.Free, p.Check(" /dev/ttyUSB1\n"));
    }

    [Fact]
    public void A_denied_port_on_Linux_names_the_one_command_with_the_devices_own_group()
    {
        Assert.Equal("This account may not use the modem at /dev/ttyACM0 yet. Run this once in a terminal, then log out and back in:\n\nsudo usermod -aG dialout sam",
                     Ports(LocalOs.Linux).Explain("/dev/ttyACM0", PortState.Denied));
        Assert.Contains("sudo usermod -aG uucp sam", Ports(LocalOs.Linux, group: _ => "uucp").Explain("/dev/ttyACM0", PortState.Denied));
    }

    [Fact]
    public void A_denied_port_whose_group_cannot_be_read_or_on_a_Mac_says_so_without_guessing_a_command()
    {
        Assert.Equal("This account may not use the modem at /dev/ttyACM0.", Ports(LocalOs.Linux, group: _ => null).Explain("/dev/ttyACM0", PortState.Denied));
        Assert.Equal("This account may not use the modem at /dev/ttyACM0.", Ports(LocalOs.Linux, group: _ => "root").Explain("/dev/ttyACM0", PortState.Denied));
        Assert.Equal("This account may not use the modem at /dev/cu.usbmodem1.", Ports(LocalOs.Mac).Explain("/dev/cu.usbmodem1", PortState.Denied));
    }

    [Fact]
    public void A_missing_port_says_to_plug_in_the_modem()
    {
        Assert.Equal("/dev/ttyACM5 is not on this computer. Plug in the modem, or choose its port.", Ports(LocalOs.Linux).Explain("/dev/ttyACM5", PortState.Missing));
    }

    [Fact]
    public void The_chosen_ports_problem_is_null_when_there_is_none()
    {
        var p = Ports(LocalOs.Linux, usable: d => d != "/dev/ttyACM0");
        Assert.Null(p.Problem("/dev/ttyUSB1"));
        Assert.Null(p.Problem(""));
        Assert.Null(p.Problem("/dev/ttyACM5"));                    // not plugged in is not a fault: it is waited for
        Assert.StartsWith("This account may not use the modem at /dev/ttyACM0 yet.", p.Problem("/dev/ttyACM0"));
    }
}
