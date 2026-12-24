// Aether Card Manager, GPL-3.0-or-later.
// Asking a router about a forward: a fake router (and one loopback socket playing a NAT-PMP gateway). No real router
// is asked, nothing is sent to a network, and no forward is made anywhere.
using System.Net;
using System.Net.Sockets;
using VibeMenuCardManager.Core.Online.Setup;

namespace VibeMenuCardManager.Tests.Online.Setup;

public class RouterProbeTests
{
    const string Wan = "urn:schemas-upnp-org:service:WANIPConnection:1";
    static readonly IPAddress Gw = IPAddress.Parse("192.168.1.1");
    const string Lan = "192.168.1.20";

    static string Description(string control = "/ctl/IPConn", string type = Wan) => $"""
        <?xml version="1.0"?><root xmlns="urn:schemas-upnp-org:device-1-0"><device>
        <deviceType>urn:schemas-upnp-org:device:InternetGatewayDevice:1</deviceType><serviceList>
        <service><serviceType>urn:schemas-upnp-org:service:Layer3Forwarding:1</serviceType><controlURL>/ctl/L3F</controlURL></service>
        </serviceList><deviceList><device><serviceList>
        <service><serviceType>{type}</serviceType><serviceId>urn:upnp-org:serviceId:WANIPConn1</serviceId>
        <controlURL>{control}</controlURL><eventSubURL>/evt/IPConn</eventSubURL></service>
        </serviceList></device></deviceList></device></root>
        """;

    static string Reply(string location) => "HTTP/1.1 200 OK\r\nCACHE-CONTROL: max-age=120\r\nST: " + Upnp.SearchTarget + "\r\nLocation: " + location + "\r\n\r\n";
    static string Ok(string action, string inner) => $"<s:Envelope><s:Body><u:{action}Response xmlns:u=\"{Wan}\">{inner}</u:{action}Response></s:Body></s:Envelope>";
    static string Fault(int code) => $"<s:Envelope><s:Body><s:Fault><detail><UPnPError xmlns=\"urn:schemas-upnp-org:control-1-0\"><errorCode>{code}</errorCode></UPnPError></detail></s:Fault></s:Body></s:Envelope>";

    /// <summary>A router: its UPnP forwards by port, its NAT-PMP answers, and everything that was asked of it.</summary>
    sealed class FakeRouter : IRouterTransport
    {
        public List<SearchReply> Search = [];
        public string? Xml;
        public string External = "203.0.113.9";
        public Dictionary<int, (string Client, string Name)> Forwards = [];
        public int AddFault;
        public Func<byte[], byte[]?>? Pmp;
        public readonly List<string> Calls = [];
        public bool Throw;

        public Task<byte[]?> AskAsync(IPEndPoint to, byte[] request, TimeSpan wait, CancellationToken ct)
        {
            Calls.Add($"udp {to} {Convert.ToHexString(request)}");
            return Task.FromResult(Pmp?.Invoke(request));
        }

        public Task<IReadOnlyList<SearchReply>> SearchAsync(string request, TimeSpan wait, CancellationToken ct)
        {
            if (Throw) throw new SocketException(10051);
            Calls.Add("search");
            return Task.FromResult<IReadOnlyList<SearchReply>>(Search);
        }

        public Task<HttpReply?> HttpAsync(Uri url, string? soapAction, string? body, CancellationToken ct)
        {
            string action = soapAction?.Trim('"').Split('#')[^1] ?? "GET";
            Calls.Add($"{action} {url}");
            if (body == null) return Task.FromResult(Xml == null ? null : new HttpReply(200, Xml));
            string Arg(string n) => Upnp.Value(body, n) ?? "";
            switch (action)
            {
                case "GetExternalIPAddress":
                    return Task.FromResult<HttpReply?>(new(200, Ok(action, $"<NewExternalIPAddress>{External}</NewExternalIPAddress>")));
                case "GetSpecificPortMappingEntry":
                    return Task.FromResult<HttpReply?>(Forwards.TryGetValue(int.Parse(Arg("NewExternalPort")), out var f)
                        ? new(200, Ok(action, $"<NewInternalPort>{Arg("NewExternalPort")}</NewInternalPort><NewInternalClient>{f.Client}</NewInternalClient><NewEnabled>1</NewEnabled><NewPortMappingDescription>{f.Name}</NewPortMappingDescription><NewLeaseDuration>0</NewLeaseDuration>"))
                        : new(500, Fault(714)));
                case "AddPortMapping":
                    if (AddFault != 0) return Task.FromResult<HttpReply?>(new(500, Fault(AddFault)));
                    Forwards[int.Parse(Arg("NewExternalPort"))] = (Arg("NewInternalClient"), Arg("NewPortMappingDescription"));
                    return Task.FromResult<HttpReply?>(new(200, Ok(action, "")));
            }
            return Task.FromResult<HttpReply?>(new(500, Fault(401)));
        }
    }

    static FakeRouter UpnpRouter() => new() { Search = [new(Gw, Reply("http://192.168.1.1:5000/rootDesc.xml"))], Xml = Description() };

    // ---- NAT-PMP's bytes (RFC 6886) ----

    [Fact]
    public void The_nat_pmp_address_request_and_its_answer()
    {
        Assert.Equal(new byte[] { 0, 0 }, NatPmp.AddressRequest());
        byte[] ok = [0, 128, 0, 0, 0, 0, 0x12, 0x34, 203, 0, 113, 9];
        Assert.Equal(IPAddress.Parse("203.0.113.9"), NatPmp.ParseAddress(ok));
        Assert.Null(NatPmp.ParseAddress([0, 128, 0, 3, 0, 0, 0, 1, 0, 0, 0, 0]));       // result 3: the router has no network
        Assert.Null(NatPmp.ParseAddress([0, 129, 0, 0, 0, 0, 0, 1, 203, 0, 113, 9]));   // another question's answer
        Assert.Null(NatPmp.ParseAddress([1, 128, 0, 0, 0, 0, 0, 1, 203, 0, 113, 9]));   // another version
        Assert.Null(NatPmp.ParseAddress(ok.AsSpan(0, 11)));
    }

    [Fact]
    public void The_nat_pmp_forward_request_and_its_answer()
    {
        // version 0, opcode 1 (UDP), reserved, internal 20011 (0x4E2B), external 20011, 7200 s (0x1C20)
        Assert.Equal(new byte[] { 0, 1, 0, 0, 0x4E, 0x2B, 0x4E, 0x2B, 0, 0, 0x1C, 0x20 }, NatPmp.MapRequest(20011, 20011, 7200));
        byte[] ok = [0, 129, 0, 0, 0, 0, 0, 9, 0x4E, 0x2B, 0x4E, 0x2B, 0, 0, 0x1C, 0x20];
        Assert.Equal(new MapResult(true, 20011, 0), NatPmp.ParseMap(ok, 20011));
        byte[] refused = [0, 129, 0, 2, 0, 0, 0, 9, 0x4E, 0x2B, 0, 0, 0, 0, 0, 0];
        Assert.Equal(new MapResult(false, 0, 2), NatPmp.ParseMap(refused, 20011));
        Assert.Null(NatPmp.ParseMap(ok, 20012));                                        // an answer about another port
        Assert.Null(NatPmp.ParseMap([0, 130, 0, 0, 0, 0, 0, 9, 0x4E, 0x2B, 0x4E, 0x2B, 0, 0, 0x1C, 0x20], 20011));   // TCP's
        Assert.Null(NatPmp.ParseMap(ok.AsSpan(0, 15), 20011));
    }

    // ---- UPnP's texts ----

    [Fact]
    public void A_search_reply_is_only_followed_to_the_device_that_sent_it_on_the_home_network()
    {
        Assert.Equal(new Uri("http://192.168.1.1:5000/rootDesc.xml"), Upnp.Location(new(Gw, Reply("http://192.168.1.1:5000/rootDesc.xml"))));
        Assert.Null(Upnp.Location(new(Gw, Reply("http://192.168.1.77:5000/rootDesc.xml"))));          // another machine
        Assert.Null(Upnp.Location(new(Gw, Reply("http://example.com/rootDesc.xml"))));                // a name, somewhere else
        Assert.Null(Upnp.Location(new(IPAddress.Parse("203.0.113.5"), Reply("http://203.0.113.5/x.xml"))));   // not on the home network
        Assert.Null(Upnp.Location(new(Gw, Reply("https://192.168.1.1/rootDesc.xml"))));
        Assert.Null(Upnp.Location(new(Gw, "HTTP/1.1 200 OK\r\n\r\n")));
    }

    [Fact]
    public void The_wan_connection_service_is_found_in_the_description_and_must_be_on_the_same_device()
    {
        var at = new Uri("http://192.168.1.1:5000/rootDesc.xml");
        Assert.Equal(new UpnpService(new Uri("http://192.168.1.1:5000/ctl/IPConn"), Wan), Upnp.FindService(Description(), at));
        Assert.Equal("urn:schemas-upnp-org:service:WANPPPConnection:1", Upnp.FindService(Description(type: "urn:schemas-upnp-org:service:WANPPPConnection:1"), at)!.ServiceType);
        Assert.Null(Upnp.FindService(Description(control: "http://203.0.113.5/ctl"), at));
        Assert.Null(Upnp.FindService(Description(type: "urn:schemas-upnp-org:service:WANCommonInterfaceConfig:1"), at));
        Assert.Null(Upnp.FindService("not xml at all", at));
    }

    [Fact]
    public void A_soap_call_names_its_action_and_escapes_its_values()
    {
        string body = Upnp.Envelope(Wan, "AddPortMapping", ("NewPortMappingDescription", "a <b> & c"), ("NewRemoteHost", ""));
        Assert.Contains($"<u:AddPortMapping xmlns:u=\"{Wan}\">", body);
        Assert.Contains("<NewPortMappingDescription>a &lt;b&gt; &amp; c</NewPortMappingDescription>", body);
        Assert.Contains("<NewRemoteHost></NewRemoteHost>", body);
        Assert.Equal($"\"{Wan}#AddPortMapping\"", Upnp.SoapAction(Wan, "AddPortMapping"));
        Assert.Equal(718, Upnp.ErrorCode(Fault(718)));
        Assert.Equal(0, Upnp.ErrorCode("<html>busy</html>"));
    }

    // ---- the probe ----

    [Fact]
    public async Task Looking_at_a_upnp_router_gives_its_outside_address_and_changes_nothing()
    {
        var router = UpnpRouter();
        var look = await new RouterProbe(router).LookAsync(Gw);
        Assert.Equal((RouterKind.Upnp, IPAddress.Parse("203.0.113.9")), (look.Kind, look.External));
        Assert.Empty(router.Forwards);
        Assert.DoesNotContain(router.Calls, c => c.StartsWith("AddPortMapping") || c.StartsWith("udp"));
    }

    [Fact]
    public async Task A_upnp_router_says_who_has_a_port()
    {
        var router = UpnpRouter();
        router.Forwards[20011] = ("192.168.1.31", "Aether Online");
        router.Forwards[20012] = (Lan, "Aether Online");
        var probe = new RouterProbe(router);
        var look = await probe.LookAsync(Gw);
        Assert.Equal(new RouterPort(PortOwner.Other, "192.168.1.31", "Aether Online"), await probe.PortAsync(look, 20011, Lan));
        Assert.Equal(PortOwner.Ours, (await probe.PortAsync(look, 20012, Lan)).Owner);
        Assert.Equal(new RouterPort(PortOwner.Free), await probe.PortAsync(look, 20013, Lan));
        Assert.Equal(2, router.Forwards.Count);                                         // asked only
        // and with PortCheck: this helper moves past the other one's port, to the one already forwarded to it
        var ports = new Dictionary<int, RouterPort>();
        for (int p = PortCheck.First; p <= PortCheck.Last; p++) ports[p] = await probe.PortAsync(look, p, Lan);
        var plan = PortCheck.Plan(_ => false, p => ports[p], Lan, look.External);
        Assert.Equal((PortAdvice.RouterAlreadySetUp, 20012), (plan.Advice, plan.Port));
        Assert.Equal([PortText.OtherHelper(20011, 20012), PortText.RouterAlreadySetUp], PortText.For(plan));
    }

    [Fact]
    public async Task Without_upnp_a_nat_pmp_gateway_gives_its_address_and_cannot_be_asked_about_a_port()
    {
        var router = new FakeRouter { Pmp = q => q.Length == 2 ? [0, 128, 0, 0, 0, 0, 0, 1, 198, 51, 100, 7] : null };
        var probe = new RouterProbe(router);
        var look = await probe.LookAsync(Gw);
        Assert.Equal((RouterKind.NatPmp, IPAddress.Parse("198.51.100.7")), (look.Kind, look.External));
        Assert.Contains("udp 192.168.1.1:5351 0000", router.Calls);
        Assert.Equal(PortOwner.Unknown, (await probe.PortAsync(look, 20011, Lan)).Owner);
        Assert.Single(router.Calls, c => c.StartsWith("udp"));                           // one question, no forward asked
    }

    [Fact]
    public async Task No_answer_at_all_is_no_router_and_a_network_error_is_too()
    {
        Assert.Equal(RouterLook.Nothing, await new RouterProbe(new FakeRouter()).LookAsync(Gw));
        Assert.Equal(RouterLook.Nothing, await new RouterProbe(new FakeRouter()).LookAsync(null));
        Assert.Equal(RouterLook.Nothing, await new RouterProbe(new FakeRouter { Throw = true }).LookAsync(Gw));
        // a reply that points somewhere else is not followed: nothing is fetched
        var odd = new FakeRouter { Search = [new(Gw, Reply("http://203.0.113.5/x.xml"))], Xml = Description() };
        Assert.Equal(RouterLook.Nothing, await new RouterProbe(odd).LookAsync(null));
        Assert.DoesNotContain(odd.Calls, c => c.StartsWith("GET"));
    }

    [Fact]
    public async Task Asking_the_fake_router_for_a_forward_names_it_and_a_refusal_gives_its_number()
    {
        var router = UpnpRouter();
        var probe = new RouterProbe(router);
        var look = await probe.LookAsync(Gw);
        Assert.Equal(new MapResult(true, 20011, 0), await probe.MapAsync(look, Gw, 20011, Lan));
        Assert.Equal((Lan, PortText.MappingName), router.Forwards[20011]);
        router.AddFault = 718;
        Assert.Equal(new MapResult(false, 0, 718), await probe.MapAsync(look, Gw, 20012, Lan));

        // NAT-PMP: taken as asked; another outside port than ours is no use
        var pmp = new FakeRouter { Pmp = q => q.Length == 2 ? [0, 128, 0, 0, 0, 0, 0, 1, 198, 51, 100, 7] : [0, 129, 0, 0, 0, 0, 0, 2, q[4], q[5], q[6], q[7], 0, 0, 0x1C, 0x20] };
        var p2 = new RouterProbe(pmp);
        var l2 = await p2.LookAsync(Gw);
        Assert.True((await p2.MapAsync(l2, Gw, 20011, Lan)).Ok);
        pmp.Pmp = q => [0, 129, 0, 0, 0, 0, 0, 2, q[4], q[5], 0x4E, 0x2C, 0, 0, 0x1C, 0x20];
        Assert.Equal(new MapResult(false, 20012, 0), await p2.MapAsync(l2, Gw, 20011, Lan));
        Assert.False((await p2.MapAsync(RouterLook.Nothing, Gw, 20011, Lan)).Ok);
    }

    [Fact]
    public async Task The_real_udp_transport_asks_a_loopback_gateway_and_gives_up_on_a_silent_one()
    {
        using var gateway = new UdpClient(new IPEndPoint(IPAddress.Loopback, 0));
        var at = (IPEndPoint)gateway.Client.LocalEndPoint!;
        var serve = Task.Run(async () =>
        {
            var q = await gateway.ReceiveAsync();
            await gateway.SendAsync(new byte[] { 0, 128, 0, 0, 0, 0, 0, 1, 198, 51, 100, 7 }, q.RemoteEndPoint);
            return q.Buffer;
        });
        var transport = new SocketRouterTransport();
        var answer = await transport.AskAsync(at, NatPmp.AddressRequest(), TimeSpan.FromSeconds(5), default);
        Assert.Equal(new byte[] { 0, 0 }, await serve);
        Assert.Equal(IPAddress.Parse("198.51.100.7"), NatPmp.ParseAddress(answer));

        using var silent = new UdpClient(new IPEndPoint(IPAddress.Loopback, 0));
        Assert.Null(await transport.AskAsync((IPEndPoint)silent.Client.LocalEndPoint!, NatPmp.AddressRequest(), TimeSpan.FromMilliseconds(300), default));
    }
}
