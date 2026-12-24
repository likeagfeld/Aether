// Aether Card Manager, GPL-3.0-or-later.
// Asking the home router about a port forward, with no library: NAT-PMP (RFC 6886: one small UDP question to the
// gateway's port 5351) and UPnP's Internet Gateway Device (a search on the home network, the router's description,
// then SOAP calls to its WANIPConnection or WANPPPConnection service).
// Look only reads: is there a router that answers, what is its outside address, and (UPnP only: NAT-PMP cannot be
// asked) who has a port. Neither protocol has a dry run, so "would it accept a forward" is only known by making
// one: Map does that and is never part of Look. Everything goes through IRouterTransport, so tests use fakes and a
// loopback socket; nothing here runs unless a caller wires it in.
using System.Buffers.Binary;
using System.Net;
using System.Net.Sockets;
using System.Security;
using System.Text;
using System.Text.RegularExpressions;

namespace VibeMenuCardManager.Core.Online.Setup;

public enum RouterKind { None, NatPmp, Upnp }
public enum PortOwner { Unknown, Free, Ours, Other }

/// <summary>Who has a UDP port on the router: the machine it goes to and the forward's name, when the router says.</summary>
public sealed record RouterPort(PortOwner Owner, string? Client = null, string? Description = null);

/// <summary>A reply to a home-network search: who sent it, and its text.</summary>
public sealed record SearchReply(IPAddress From, string Text);

public sealed record HttpReply(int Status, string Body);

public interface IRouterTransport
{
    /// <summary>Sends one datagram and returns the first reply from that address, or null when none came in time.</summary>
    Task<byte[]?> AskAsync(IPEndPoint to, byte[] request, TimeSpan wait, CancellationToken ct);
    /// <summary>Sends a search to the home network's UPnP group (239.255.255.250:1900) and returns the replies.</summary>
    Task<IReadOnlyList<SearchReply>> SearchAsync(string request, TimeSpan wait, CancellationToken ct);
    /// <summary>A GET (body null) or a SOAP POST; null when the device did not answer.</summary>
    Task<HttpReply?> HttpAsync(Uri url, string? soapAction, string? body, CancellationToken ct);
}

/// <summary>A router's UPnP service: where its calls go and which service it is.</summary>
public sealed record UpnpService(Uri Control, string ServiceType);

/// <param name="Kind">How the router answered (None: it did not).</param>
/// <param name="External">Its outside address, when it said.</param>
/// <param name="Upnp">Its UPnP service, for PortAsync and Map.</param>
public sealed record RouterLook(RouterKind Kind, IPAddress? External, UpnpService? Upnp = null)
{
    public static readonly RouterLook Nothing = new(RouterKind.None, null);
}

/// <param name="Ok">The router made (or already had) the forward.</param>
/// <param name="ExternalPort">The outside port it gave (NAT-PMP may give another than asked).</param>
/// <param name="Code">The router's error number when it refused, else 0.</param>
public sealed record MapResult(bool Ok, int ExternalPort, int Code);

public static class NatPmp
{
    public const int Port = 5351;
    public const byte Udp = 1;

    public static byte[] AddressRequest() => [0, 0];

    /// <summary>The gateway's outside address; null for a reply that is not a good answer to AddressRequest.</summary>
    public static IPAddress? ParseAddress(ReadOnlySpan<byte> r)
    {
        if (r.Length < 12 || r[0] != 0 || r[1] != 128 || BinaryPrimitives.ReadUInt16BigEndian(r[2..]) != 0) return null;
        return new IPAddress(r.Slice(8, 4));
    }

    /// <summary>A forward of UDP `externalPort` to this machine's `internalPort` for `seconds` (0 with external 0 removes it).</summary>
    public static byte[] MapRequest(int internalPort, int externalPort, uint seconds)
    {
        var b = new byte[12];
        b[1] = Udp;
        BinaryPrimitives.WriteUInt16BigEndian(b.AsSpan(4), (ushort)internalPort);
        BinaryPrimitives.WriteUInt16BigEndian(b.AsSpan(6), (ushort)externalPort);
        BinaryPrimitives.WriteUInt32BigEndian(b.AsSpan(8), seconds);
        return b;
    }

    /// <summary>The answer to MapRequest for `internalPort`; null for anything else.</summary>
    public static MapResult? ParseMap(ReadOnlySpan<byte> r, int internalPort)
    {
        if (r.Length < 16 || r[0] != 0 || r[1] != 128 + Udp) return null;
        int code = BinaryPrimitives.ReadUInt16BigEndian(r[2..]);
        if (BinaryPrimitives.ReadUInt16BigEndian(r[8..]) != internalPort) return null;
        return new MapResult(code == 0, BinaryPrimitives.ReadUInt16BigEndian(r[10..]), code);
    }
}

public static partial class Upnp
{
    public const string SearchTarget = "urn:schemas-upnp-org:device:InternetGatewayDevice:1";
    public static readonly string SearchRequest =
        "M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: \"ssdp:discover\"\r\nMX: 2\r\nST: " + SearchTarget + "\r\n\r\n";

    static readonly string[] Services =
    [
        "urn:schemas-upnp-org:service:WANIPConnection:1", "urn:schemas-upnp-org:service:WANIPConnection:2",
        "urn:schemas-upnp-org:service:WANPPPConnection:1",
    ];

    [GeneratedRegex(@"^LOCATION:\s*(\S+)\s*$", RegexOptions.IgnoreCase | RegexOptions.Multiline)] private static partial Regex LocationLine();
    [GeneratedRegex(@"<service>.*?</service>", RegexOptions.Singleline | RegexOptions.IgnoreCase)] private static partial Regex ServiceBlock();

    /// <summary>The description's address from a search reply, only when it is on the device that replied and that
    /// device is on the home network (never an address somewhere else).</summary>
    public static Uri? Location(SearchReply reply)
    {
        var m = LocationLine().Match(reply.Text);
        if (!m.Success || !Uri.TryCreate(m.Groups[1].Value, UriKind.Absolute, out var u) || u.Scheme != Uri.UriSchemeHttp) return null;
        if (!IPAddress.TryParse(u.Host, out var host) || !host.Equals(reply.From) || RouterProbe.IsPublic(host)) return null;
        return u;
    }

    static string? Tag(string xml, string name)
    {
        var m = Regex.Match(xml, $@"<(?:\w+:)?{Regex.Escape(name)}(?:\s[^>]*)?>\s*(.*?)\s*</(?:\w+:)?{Regex.Escape(name)}>", RegexOptions.Singleline | RegexOptions.IgnoreCase);
        return m.Success ? WebUtility.HtmlDecode(m.Groups[1].Value) : null;
    }

    /// <summary>The WAN connection service in a device description fetched from `location`; its control address must
    /// be on that same device.</summary>
    public static UpnpService? FindService(string description, Uri location)
    {
        foreach (System.Text.RegularExpressions.Match s in ServiceBlock().Matches(description))
        {
            string? type = Tag(s.Value, "serviceType"), control = Tag(s.Value, "controlURL");
            if (type == null || control == null || !Services.Contains(type, StringComparer.OrdinalIgnoreCase)) continue;
            if (!Uri.TryCreate(location, control, out var u) || u.Scheme != Uri.UriSchemeHttp || u.Host != location.Host) continue;
            return new UpnpService(u, type);
        }
        return null;
    }

    /// <summary>A SOAP call's body.</summary>
    public static string Envelope(string serviceType, string action, params (string Name, string Value)[] args)
    {
        var s = new StringBuilder("<?xml version=\"1.0\"?>\r\n<s:Envelope xmlns:s=\"http://schemas.xmlsoap.org/soap/envelope/\" " +
                                  "s:encodingStyle=\"http://schemas.xmlsoap.org/soap/encoding/\"><s:Body>");
        s.Append("<u:").Append(action).Append(" xmlns:u=\"").Append(serviceType).Append("\">");
        foreach (var (n, v) in args) s.Append('<').Append(n).Append('>').Append(SecurityElement.Escape(v)).Append("</").Append(n).Append('>');
        return s.Append("</u:").Append(action).Append("></s:Body></s:Envelope>").ToString();
    }

    public static string SoapAction(string serviceType, string action) => $"\"{serviceType}#{action}\"";

    /// <summary>The UPnP error number in a refused call's body (714: no such forward; 718: the port is another
    /// machine's; 725: only forwards without an end time), else 0.</summary>
    public static int ErrorCode(string body) => int.TryParse(Tag(body, "errorCode"), out int n) ? n : 0;

    public static string? Value(string body, string name) => Tag(body, name);
}

public sealed class RouterProbe(IRouterTransport transport, TimeSpan? wait = null)
{
    readonly TimeSpan _wait = wait ?? TimeSpan.FromSeconds(2);

    /// <summary>An address other players can reach: not a home-network one, not a provider's shared one (100.64.0.0/10),
    /// not loopback, link-local or unset.</summary>
    public static bool IsPublic(IPAddress a)
    {
        if (a.AddressFamily != AddressFamily.InterNetwork) return !(a.IsIPv6LinkLocal || a.IsIPv6SiteLocal || IPAddress.IsLoopback(a) || a.Equals(IPAddress.IPv6Any));
        var b = a.GetAddressBytes();
        return !(b[0] is 10 or 127 or 0 || b[0] >= 224
                 || (b[0] == 172 && b[1] is >= 16 and <= 31) || (b[0] == 192 && b[1] == 168)
                 || (b[0] == 100 && b[1] is >= 64 and <= 127) || (b[0] == 169 && b[1] == 254));
    }

    /// <summary>Is there a router that answers, and what is its outside address. UPnP first (it can also be asked
    /// about a port), then NAT-PMP at `gateway`. Nothing on the router changes.</summary>
    public async Task<RouterLook> LookAsync(IPAddress? gateway, CancellationToken ct = default)
    {
        try
        {
            foreach (var reply in await transport.SearchAsync(Upnp.SearchRequest, _wait, ct))
            {
                if (Upnp.Location(reply) is not { } location) continue;
                if (await transport.HttpAsync(location, null, null, ct) is not { Status: 200 } d || Upnp.FindService(d.Body, location) is not { } service) continue;
                var r = await transport.HttpAsync(service.Control, Upnp.SoapAction(service.ServiceType, "GetExternalIPAddress"),
                                                  Upnp.Envelope(service.ServiceType, "GetExternalIPAddress"), ct);
                IPAddress? ext = r is { Status: 200 } && IPAddress.TryParse(Upnp.Value(r.Body, "NewExternalIPAddress"), out var a) ? a : null;
                return new RouterLook(RouterKind.Upnp, ext, service);
            }
            if (gateway != null && await transport.AskAsync(new IPEndPoint(gateway, NatPmp.Port), NatPmp.AddressRequest(), _wait, ct) is { } answer
                && NatPmp.ParseAddress(answer) is { } external)
                return new RouterLook(RouterKind.NatPmp, external);
        }
        catch (Exception e) when (e is SocketException or IOException or HttpRequestException or TaskCanceledException) { }
        return RouterLook.Nothing;
    }

    /// <summary>Who has UDP `port` on the router (UPnP only; Unknown otherwise). `lanAddress`: this machine's.</summary>
    public async Task<RouterPort> PortAsync(RouterLook look, int port, string? lanAddress, CancellationToken ct = default)
    {
        if (look.Upnp is not { } s) return new(PortOwner.Unknown);
        try
        {
            var r = await transport.HttpAsync(s.Control, Upnp.SoapAction(s.ServiceType, "GetSpecificPortMappingEntry"),
                Upnp.Envelope(s.ServiceType, "GetSpecificPortMappingEntry", ("NewRemoteHost", ""), ("NewExternalPort", port.ToString()), ("NewProtocol", "UDP")), ct);
            if (r == null) return new(PortOwner.Unknown);
            if (r.Status != 200) return new(Upnp.ErrorCode(r.Body) == 714 ? PortOwner.Free : PortOwner.Unknown);
            string? client = Upnp.Value(r.Body, "NewInternalClient"), name = Upnp.Value(r.Body, "NewPortMappingDescription");
            if (string.IsNullOrEmpty(client)) return new(PortOwner.Unknown);
            return new(client == lanAddress ? PortOwner.Ours : PortOwner.Other, client, name);
        }
        catch (Exception e) when (e is SocketException or IOException or HttpRequestException or TaskCanceledException) { return new(PortOwner.Unknown); }
    }

    /// <summary>Asks the router to forward UDP `port` to this machine. This CHANGES the router. UPnP: a forward named
    /// PortText.MappingName with no end time (a router that only takes those says so with 725 otherwise). NAT-PMP: for
    /// `seconds`, and it must be asked again before they run out (by whoever stays running).</summary>
    public async Task<MapResult> MapAsync(RouterLook look, IPAddress? gateway, int port, string lanAddress, uint seconds = 7200, CancellationToken ct = default)
    {
        try
        {
            if (look.Upnp is { } s)
            {
                var r = await transport.HttpAsync(s.Control, Upnp.SoapAction(s.ServiceType, "AddPortMapping"),
                    Upnp.Envelope(s.ServiceType, "AddPortMapping", ("NewRemoteHost", ""), ("NewExternalPort", port.ToString()), ("NewProtocol", "UDP"),
                                  ("NewInternalPort", port.ToString()), ("NewInternalClient", lanAddress), ("NewEnabled", "1"),
                                  ("NewPortMappingDescription", PortText.MappingName), ("NewLeaseDuration", "0")), ct);
                if (r == null) return new(false, 0, 0);
                return r.Status == 200 ? new(true, port, 0) : new(false, 0, Upnp.ErrorCode(r.Body));
            }
            if (look.Kind == RouterKind.NatPmp && gateway != null
                && await transport.AskAsync(new IPEndPoint(gateway, NatPmp.Port), NatPmp.MapRequest(port, port, seconds), _wait, ct) is { } answer
                && NatPmp.ParseMap(answer, port) is { } m)
                return m.Ok && m.ExternalPort != port ? m with { Ok = false } : m;      // another outside port is no use: peers are told ours
        }
        catch (Exception e) when (e is SocketException or IOException or HttpRequestException or TaskCanceledException) { }
        return new(false, 0, 0);
    }
}

/// <summary>The real network. Used by nothing until a caller wires RouterProbe in.</summary>
public sealed class SocketRouterTransport : IRouterTransport
{
    public async Task<byte[]?> AskAsync(IPEndPoint to, byte[] request, TimeSpan wait, CancellationToken ct)
    {
        using var udp = new UdpClient(to.AddressFamily);
        using var stop = CancellationTokenSource.CreateLinkedTokenSource(ct);
        stop.CancelAfter(wait);
        try
        {
            await udp.SendAsync(request, to, stop.Token);
            while (true)
            {
                var r = await udp.ReceiveAsync(stop.Token);
                if (r.RemoteEndPoint.Address.Equals(to.Address)) return r.Buffer;
            }
        }
        catch (OperationCanceledException) when (!ct.IsCancellationRequested) { return null; }
        catch (SocketException) { return null; }
    }

    public async Task<IReadOnlyList<SearchReply>> SearchAsync(string request, TimeSpan wait, CancellationToken ct)
    {
        var got = new List<SearchReply>();
        using var udp = new UdpClient(AddressFamily.InterNetwork);
        using var stop = CancellationTokenSource.CreateLinkedTokenSource(ct);
        stop.CancelAfter(wait);
        try
        {
            await udp.SendAsync(Encoding.ASCII.GetBytes(request), new IPEndPoint(IPAddress.Parse("239.255.255.250"), 1900), stop.Token);
            while (got.Count < 16)
            {
                var r = await udp.ReceiveAsync(stop.Token);
                got.Add(new SearchReply(r.RemoteEndPoint.Address, Encoding.ASCII.GetString(r.Buffer)));
            }
        }
        catch (OperationCanceledException) when (!ct.IsCancellationRequested) { }
        catch (SocketException) { }
        return got;
    }

    public async Task<HttpReply?> HttpAsync(Uri url, string? soapAction, string? body, CancellationToken ct)
    {
        using var http = new HttpClient(new SocketsHttpHandler { AllowAutoRedirect = false, UseProxy = false }) { Timeout = TimeSpan.FromSeconds(5) };
        using var req = new HttpRequestMessage(body == null ? HttpMethod.Get : HttpMethod.Post, url);
        if (body != null)
        {
            req.Content = new StringContent(body, Encoding.UTF8, "text/xml");
            if (soapAction != null) req.Headers.TryAddWithoutValidation("SOAPAction", soapAction);
        }
        try
        {
            using var r = await http.SendAsync(req, ct);
            string text = await r.Content.ReadAsStringAsync(ct);
            return new HttpReply((int)r.StatusCode, text.Length > 262144 ? text[..262144] : text);
        }
        catch (Exception e) when (e is HttpRequestException or TaskCanceledException or IOException) { return null; }
    }
}
