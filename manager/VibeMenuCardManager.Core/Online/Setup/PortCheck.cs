// Aether Card Manager, GPL-3.0-or-later.
// The helper's link port. The helper listens twice on 20011 (OwnTunnel.HelperSpec, the installers): TCP on
// 127.0.0.1 for the tunnel's dial code (--port), and UDP on every address for the other players' helpers
// (--udp-port), which is the one a router forwards. Its own range for several helpers is 20011 to 20019 (the
// helper's LAN_PORTS). This file answers: is the UDP port taken on this PC, which is the next free one, and, with a
// router's answer (RouterProbe), what the player should be told (PortText). It changes nothing by itself.
using System.Net;
using System.Net.NetworkInformation;

namespace VibeMenuCardManager.Core.Online.Setup;

public enum PortAdvice
{
    /// <summary>The router made the forward when asked.</summary>
    RouterSetUp,
    /// <summary>The router already forwards the port to this machine.</summary>
    RouterAlreadySetUp,
    /// <summary>No router answered, or it refused: the player forwards the port.</summary>
    ByHand,
    /// <summary>The router's address is not a public one (a second router, or the provider shares addresses).</summary>
    NoPublicAddress,
    /// <summary>Every port of the range is in use.</summary>
    NoFreePort,
}

/// <param name="Port">The port this helper should use.</param>
/// <param name="First">The usual port, when `Port` is another one (else the same).</param>
/// <param name="Address">This machine's address on the home network (for a forward made by hand).</param>
/// <param name="BusyHere">The usual port is taken on this machine.</param>
/// <param name="BusyOnNetwork">The router forwards the usual port to another machine.</param>
/// <param name="OtherIsAether">That forward was made by an Aether helper.</param>
public sealed record PortPlan(PortAdvice Advice, int Port, int First, string? Address, bool BusyHere, bool BusyOnNetwork, bool OtherIsAether)
{
    public bool Moved => Port != First;
}

public static class PortCheck
{
    /// <summary>The helper's usual link port, and the last of the range it shares with other helpers.</summary>
    public const int First = SetupChecks.HelperPort, Last = 20019;

    /// <summary>Something on this computer listens on UDP `port` (read from the system's table: nothing is sent, nothing bound).</summary>
    public static bool UdpTaken(int port)
    {
        try { return IPGlobalProperties.GetIPGlobalProperties().GetActiveUdpListeners().Any(e => e.Port == port); }
        catch (NetworkInformationException) { return false; }
    }

    /// <summary>The first port from `from` to `last` that `taken` does not name; null when all are.</summary>
    public static int? NextFree(int from, Func<int, bool> taken, int last = Last)
    {
        for (int p = from; p <= last && p <= 65535; p++)
            if (p > 0 && !taken(p)) return p;
        return null;
    }

    /// <summary>What to do and say. `takenHere`: UdpTaken on the helper's machine. `router`: RouterProbe's answer for
    /// each port asked (null: no router answered). `mapped`: the router made the forward for the chosen port when
    /// asked (null: it was not asked).</summary>
    public static PortPlan Plan(Func<int, bool> takenHere, Func<int, RouterPort?>? router, string? address, IPAddress? external = null, bool? mapped = null,
                                int first = First, int last = Last)
    {
        bool busyHere = takenHere(first);
        var usual = router?.Invoke(first);
        bool busyNet = usual is { Owner: PortOwner.Other };
        bool aether = busyNet && (usual!.Description ?? "").StartsWith(PortText.MappingName, StringComparison.OrdinalIgnoreCase);
        int? port = NextFree(first, p => takenHere(p) || router?.Invoke(p) is { Owner: PortOwner.Other }, last);
        if (port == null) return new(PortAdvice.NoFreePort, first, first, address, busyHere, busyNet, aether);
        PortAdvice advice =
            external != null && !RouterProbe.IsPublic(external) ? PortAdvice.NoPublicAddress
            : router?.Invoke(port.Value) is { Owner: PortOwner.Ours } ? PortAdvice.RouterAlreadySetUp
            : mapped == true ? PortAdvice.RouterSetUp
            : PortAdvice.ByHand;
        return new(advice, port.Value, first, address, busyHere, busyNet, aether);
    }
}
