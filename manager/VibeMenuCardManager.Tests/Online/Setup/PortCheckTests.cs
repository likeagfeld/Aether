// Aether Card Manager, GPL-3.0-or-later.
// The helper's port: taken on this PC, the next free one, and the lines for each outcome. Loopback sockets and fakes
// only: nothing is sent to a network and no router is asked.
using System.Net;
using System.Net.Sockets;
using VibeMenuCardManager.Core.Online.Setup;

namespace VibeMenuCardManager.Tests.Online.Setup;

public class PortCheckTests
{
    const string Lan = "192.168.1.20";

    [Fact]
    public void The_helpers_port_and_range_are_the_ones_the_helper_and_the_installers_use()
    {
        Assert.Equal(20011, PortCheck.First);
        Assert.Equal(20019, PortCheck.Last);
        string helper = File.ReadAllText(Path.Combine(Repo.Root, "online", "helper", "sbhelper.py"));
        Assert.Contains("DEFAULT_UDP_PORT = 20011", helper);
        Assert.Contains("LAN_PORTS = tuple(range(20011, 20020))", helper);
        Assert.Contains("\"--udp-port\", \"20011\"", File.ReadAllText(Path.Combine(Repo.Root, "manager", "VibeMenuCardManager.Core", "Online", "Setup", "OwnTunnel.cs")));
    }

    [Fact]
    public void A_bound_udp_port_on_this_computer_is_taken_and_free_again_once_closed()
    {
        int port;
        using (var udp = new UdpClient(new IPEndPoint(IPAddress.Loopback, 0)))
        {
            port = ((IPEndPoint)udp.Client.LocalEndPoint!).Port;
            Assert.True(PortCheck.UdpTaken(port));
            Assert.Equal(port + 1, PortCheck.NextFree(port, p => p == port || (p != port + 1 && PortCheck.UdpTaken(p)), port + 1));
        }
        Assert.False(PortCheck.UdpTaken(port));
    }

    [Fact]
    public void The_next_free_port_is_the_first_one_not_taken_and_none_when_all_are()
    {
        Assert.Equal(20011, PortCheck.NextFree(20011, _ => false));
        Assert.Equal(20013, PortCheck.NextFree(20011, p => p is 20011 or 20012));
        Assert.Null(PortCheck.NextFree(20011, _ => true));
        Assert.Null(PortCheck.NextFree(20019, p => p == 20019));
        Assert.Equal(20019, PortCheck.NextFree(20019, _ => false));
    }

    [Fact]
    public void No_router_answer_means_set_it_up_by_hand_with_the_port_and_this_machines_address()
    {
        var plan = PortCheck.Plan(_ => false, null, Lan);
        Assert.Equal((PortAdvice.ByHand, 20011, false), (plan.Advice, plan.Port, plan.Moved));
        Assert.Equal(["Set up your router by hand: forward UDP port 20011 to 192.168.1.20."], PortText.For(plan));
        Assert.Equal(["Set up your router by hand: forward UDP port 20011 to this computer."], PortText.For(PortCheck.Plan(_ => false, null, null)));
    }

    [Fact]
    public void A_router_that_made_the_forward_or_already_has_it_says_so()
    {
        Assert.Equal([PortText.RouterSetUp], PortText.For(PortCheck.Plan(_ => false, _ => new RouterPort(PortOwner.Free), Lan, IPAddress.Parse("203.0.113.9"), mapped: true)));
        Assert.Equal("Your router was set up for Aether Online.", PortText.RouterSetUp);
        Assert.Equal([PortText.RouterAlreadySetUp], PortText.For(PortCheck.Plan(_ => false, _ => new RouterPort(PortOwner.Ours, Lan, "Aether Online"), Lan)));
        // it refused (or was not asked): by hand
        Assert.Equal(PortAdvice.ByHand, PortCheck.Plan(_ => false, _ => new RouterPort(PortOwner.Free), Lan, mapped: false).Advice);
    }

    [Fact]
    public void Another_helper_on_the_network_moves_this_one_to_the_next_port_and_says_both()
    {
        RouterPort? Router(int p) => p == 20011 ? new RouterPort(PortOwner.Other, "192.168.1.31", "Aether Online") : new RouterPort(PortOwner.Free);
        var plan = PortCheck.Plan(_ => false, Router, Lan);
        Assert.Equal((20012, true, true, true, false), (plan.Port, plan.Moved, plan.BusyOnNetwork, plan.OtherIsAether, plan.BusyHere));
        Assert.Equal(["Another Aether helper on this network already uses port 20011; this one uses 20012.",
                      "Set up your router by hand: forward UDP port 20012 to 192.168.1.20."], PortText.For(plan));
        // a forward that is not Aether's is not called a helper
        var other = PortCheck.Plan(_ => false, p => p == 20011 ? new RouterPort(PortOwner.Other, "192.168.1.31", "game console") : null, Lan);
        Assert.Equal("Another device on this network already uses port 20011; this helper uses 20012.", PortText.For(other)[0]);
    }

    [Fact]
    public void A_port_taken_on_this_computer_moves_the_helper_and_all_taken_says_so()
    {
        var plan = PortCheck.Plan(p => p is 20011 or 20012, null, Lan);
        Assert.Equal((20013, true), (plan.Port, plan.BusyHere));
        Assert.Equal("Another program on this computer already uses port 20011; this helper uses 20013.", PortText.For(plan)[0]);
        var none = PortCheck.Plan(_ => true, null, Lan);
        Assert.Equal(PortAdvice.NoFreePort, none.Advice);
        Assert.Equal(["Ports 20011 to 20019 are all in use. Stop another Aether helper, then try again."], PortText.For(none));
    }

    [Fact]
    public void A_router_without_a_public_address_is_said_instead_of_a_forward()
    {
        foreach (var a in new[] { "100.64.3.2", "10.0.0.5", "192.168.0.2", "172.20.1.1" })
            Assert.Equal([PortText.NoPublicAddress], PortText.For(PortCheck.Plan(_ => false, _ => new RouterPort(PortOwner.Free), Lan, IPAddress.Parse(a), mapped: true)));
        Assert.True(RouterProbe.IsPublic(IPAddress.Parse("203.0.113.9")));
        Assert.True(RouterProbe.IsPublic(IPAddress.Parse("172.32.0.1")));
        Assert.True(RouterProbe.IsPublic(IPAddress.Parse("100.128.0.1")));
        foreach (var a in new[] { "127.0.0.1", "169.254.1.1", "0.0.0.0", "224.0.0.1" }) Assert.False(RouterProbe.IsPublic(IPAddress.Parse(a)));
    }

    [Fact]
    public void Every_line_is_short_and_names_no_internals()
    {
        string[] all = [PortText.RouterSetUp, PortText.RouterAlreadySetUp, PortText.ByHand(20011, Lan), PortText.OtherHelper(20011, 20012), PortText.OtherDevice(20011, 20012),
                        PortText.BusyHere(20011, 20012), PortText.NoFreePort(20011, 20019), PortText.NoPublicAddress, PortText.Firewall, PortText.PublicNetwork];
        foreach (var s in all)
        {
            Assert.True(s.Length <= 140, s);
            foreach (var word in new[] { "UPnP", "NAT", "SOAP", "IGD", "sbhelper", "mapping" }) Assert.DoesNotContain(word, s, StringComparison.OrdinalIgnoreCase);
        }
    }
}
