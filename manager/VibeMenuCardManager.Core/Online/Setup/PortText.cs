// Aether Card Manager, GPL-3.0-or-later.
// Every line the player reads about the helper's port and the router, in one place.
namespace VibeMenuCardManager.Core.Online.Setup;

public static class PortText
{
    /// <summary>The name a forward made for Aether carries in the router's list (and how another helper's is known).</summary>
    public const string MappingName = "Aether Online";

    public const string RouterSetUp = "Your router was set up for Aether Online.";
    public const string RouterAlreadySetUp = "Your router is already set up for Aether Online.";
    public static string ByHand(int port, string? address) =>
        $"Set up your router by hand: forward UDP port {port} to {address ?? "this computer"}.";
    public static string OtherHelper(int port, int next) =>
        $"Another Aether helper on this network already uses port {port}; this one uses {next}.";
    public static string OtherDevice(int port, int next) =>
        $"Another device on this network already uses port {port}; this helper uses {next}.";
    public static string BusyHere(int port, int next) =>
        $"Another program on this computer already uses port {port}; this helper uses {next}.";
    public static string NoFreePort(int first, int last) =>
        $"Ports {first} to {last} are all in use. Stop another Aether helper, then try again.";
    public const string NoPublicAddress =
        "Your router has no public internet address, so other players may not be able to link to you. Ask your internet provider about it.";
    public const string Firewall = "If other players can't link to you, allow the Aether helper through Windows Firewall.";
    public const string PublicNetwork = "Windows treats this network as Public. Set it to Private in Windows' network settings so other players can link to you.";

    /// <summary>The lines for a plan, the port's own first: at most two.</summary>
    public static IReadOnlyList<string> For(PortPlan p)
    {
        var lines = new List<string>();
        if (p.Advice == PortAdvice.NoFreePort) return [NoFreePort(p.First, PortCheck.Last)];
        if (p.Moved)
            lines.Add(p.BusyHere ? BusyHere(p.First, p.Port) : p.OtherIsAether ? OtherHelper(p.First, p.Port) : OtherDevice(p.First, p.Port));
        lines.Add(p.Advice switch
        {
            PortAdvice.RouterSetUp => RouterSetUp,
            PortAdvice.RouterAlreadySetUp => RouterAlreadySetUp,
            PortAdvice.NoPublicAddress => NoPublicAddress,
            _ => ByHand(p.Port, p.Address),
        });
        return lines;
    }
}
