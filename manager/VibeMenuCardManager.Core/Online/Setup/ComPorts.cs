// Aether Card Manager, GPL-3.0-or-later.
// The modem's COM port, checked before Aether's own tunnel starts: listed and free (opened, then closed at once), held
// by another program (most likely the user's own netlink.py, which Aether never stops: Start says so and waits), or
// not there at all.
using System.IO.Ports;

namespace VibeMenuCardManager.Core.Online.Setup;

public enum PortState { Free, Busy, Missing }

public sealed class ComPorts
{
    readonly Func<IEnumerable<string>> _names;
    readonly Func<string, IDisposable> _open;

    public ComPorts(Func<IEnumerable<string>>? names = null, Func<string, IDisposable>? open = null)
    {
        _names = names ?? SerialPort.GetPortNames;
        _open = open ?? OpenReal;
    }

    static IDisposable OpenReal(string name)
    {
        var p = new SerialPort(name);
        try { p.Open(); }
        catch { p.Dispose(); throw; }
        return p;
    }

    /// <summary>The PC's serial ports, for the picker.</summary>
    public IReadOnlyList<string> Names() => _names().Distinct(StringComparer.OrdinalIgnoreCase).Order(StringComparer.OrdinalIgnoreCase).ToList();

    /// <summary>Missing when the PC does not list it (never opened then); Busy when opening is refused.</summary>
    public PortState Check(string port)
    {
        var name = _names().FirstOrDefault(n => string.Equals(n, port.Trim(), StringComparison.OrdinalIgnoreCase));
        if (name == null) return PortState.Missing;
        try
        {
            using (_open(name)) { }
            return PortState.Free;
        }
        catch (UnauthorizedAccessException) { return PortState.Busy; }
        catch (IOException) { return PortState.Missing; }
    }

    public bool PortFree(string port) => Check(port) == PortState.Free;

    public static string Explain(string port, PortState s) => s switch
    {
        PortState.Busy => $"Your own NetLink tunnel (or another program) is using {port}. Close it, then press Start.",
        PortState.Missing => $"{port} is not on this PC. Plug in the modem, or choose its port.",
        _ => $"{port} is free.",
    };
}
