// Aether Card Manager, GPL-3.0-or-later.
// Checks the modem's COM port before the tunnel starts: free, held by another program (which is never stopped), or missing.
using System.IO.Ports;

namespace VibeMenuCardManager.Core.Online.Setup;

/// <summary>Denied: the port is there, but this account may not open it (Mac, Linux).</summary>
public enum PortState { Free, Busy, Missing, Denied }

public sealed class ComPorts
{
    readonly Func<IEnumerable<string>> _names;
    readonly Func<string, IDisposable> _open;
    readonly Func<string, bool> _probe;

    public ComPorts(Func<IEnumerable<string>>? names = null, Func<string, IDisposable>? open = null, Func<string, bool>? probe = null)
    {
        _names = names ?? SerialPort.GetPortNames;
        _open = open ?? OpenReal;
        _probe = probe ?? IsVoiceModem;
    }

    /// <summary>The first free port with a voice modem on it, asked as eaudunord's tunnel.py does; null when there is
    /// none.</summary>
    public string? DetectModem() => Names().FirstOrDefault(p => Check(p) == PortState.Free && _probe(p));

    static bool IsVoiceModem(string name)
    {
        try
        {
            using var p = new SerialPort(name, 115200) { ReadTimeout = 1000, WriteTimeout = 1000, NewLine = "\r" };
            p.Open();
            return Ask(p, "AT") && Ask(p, "AT+FCLASS=8");
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or TimeoutException or InvalidOperationException or ArgumentException) { return false; }

        static bool Ask(SerialPort p, string cmd)
        {
            p.DiscardInBuffer();
            p.Write(cmd + "\r");
            var until = DateTime.UtcNow.AddSeconds(1.5);
            var got = "";
            while (DateTime.UtcNow < until)
            {
                try { got += p.ReadExisting(); } catch (TimeoutException) { }
                if (got.Contains("OK", StringComparison.Ordinal)) return true;
                if (got.Contains("ERROR", StringComparison.Ordinal)) return false;
                Thread.Sleep(50);
            }
            return false;
        }
    }

    static IDisposable OpenReal(string name)
    {
        var p = new SerialPort(name);
        try { p.Open(); }
        catch { p.Dispose(); throw; }
        return p;
    }

    public IReadOnlyList<string> Names() => _names().Distinct(StringComparer.OrdinalIgnoreCase).Order(StringComparer.OrdinalIgnoreCase).ToList();

    /// <summary>Opens and closes the port to see whether it is free. A port the PC does not list is never opened.</summary>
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
        PortState.Denied => $"This account may not use the modem at {port}.",
        _ => $"{port} is free.",
    };
}
