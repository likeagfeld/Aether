// Aether Card Manager, GPL-3.0-or-later.
// The modem's port on a Mac or on Linux: the USB serial devices in /dev (Linux: ttyACM*, ttyUSB*; a Mac: the calling
// side, cu.usbmodem* and cu.usbserial*), whether the chosen one is there, and whether this account may open it (asked
// of the system with access(2): the device itself is never opened, so a running tunnel is not disturbed). On Linux a
// serial device belongs to a group (dialout on most systems, uucp on some) the account has to be in: the player is
// told the one command; the Card Manager never runs sudo.
using System.Diagnostics;
using System.Runtime.InteropServices;

namespace VibeMenuCardManager.Core.Online.Setup;

public sealed class UnixPorts
{
    readonly LocalOs _os;
    readonly Func<IEnumerable<string>> _devices;
    readonly Func<string, bool> _exists, _usable;
    readonly Func<string, string?> _group;
    readonly string _user;

    /// <param name="devices">Everything in /dev, as full paths.</param>
    /// <param name="usable">This account may read and write the device.</param>
    /// <param name="groupOf">The device's group name, or null when it cannot be read.</param>
    public UnixPorts(LocalOs os, Func<IEnumerable<string>>? devices = null, Func<string, bool>? exists = null, Func<string, bool>? usable = null,
                     Func<string, string?>? groupOf = null, string? user = null)
    {
        _os = os;
        _devices = devices ?? (() => Directory.Exists("/dev") ? Directory.EnumerateFileSystemEntries("/dev") : []);
        _exists = exists ?? (p => File.Exists(p) || Directory.Exists(p));
        _usable = usable ?? (p => access(p, 6) == 0);                  // R_OK | W_OK
        _group = groupOf ?? GroupOf;
        _user = user ?? Environment.UserName;
    }

    [DllImport("libc", SetLastError = true)]
    static extern int access(string path, int mode);

    static string? GroupOf(string device)
    {
        try
        {
            var psi = new ProcessStartInfo("stat") { RedirectStandardOutput = true, RedirectStandardError = true, UseShellExecute = false };
            foreach (var a in new[] { "-c", "%G", device }) psi.ArgumentList.Add(a);
            using var p = Process.Start(psi);
            if (p == null) return null;
            var o = p.StandardOutput.ReadToEnd().Trim();
            p.WaitForExit(3000);
            return p.ExitCode == 0 && o.Length > 0 && o.All(c => char.IsLetterOrDigit(c) || c is '-' or '_') ? o : null;
        }
        catch (Exception e) when (e is System.ComponentModel.Win32Exception or InvalidOperationException or IOException) { return null; }
    }

    static int Number(string s) => int.TryParse(new string(s.Reverse().TakeWhile(char.IsDigit).Reverse().ToArray()), out int n) ? n : 0;

    /// <summary>The USB modems and serial adapters, for the picker.</summary>
    public IReadOnlyList<string> Names()
    {
        string[] starts = _os == LocalOs.Mac ? ["/dev/cu.usbmodem", "/dev/cu.usbserial"] : ["/dev/ttyACM", "/dev/ttyUSB"];
        return _devices().Where(d => starts.Any(s => d.StartsWith(s, StringComparison.Ordinal))).Distinct()
                         .OrderBy(d => starts.First(s => d.StartsWith(s, StringComparison.Ordinal)), StringComparer.Ordinal).ThenBy(Number).ThenBy(d => d, StringComparer.Ordinal).ToList();
    }

    /// <summary>The port, when there is exactly one to choose from; else null (the player chooses).</summary>
    public string? DetectModem() => Names() is [var only] ? only : null;

    public PortState Check(string port)
    {
        port = port.Trim();
        if (port.Length == 0 || !_exists(port)) return PortState.Missing;
        return _usable(port) ? PortState.Free : PortState.Denied;
    }

    public string Explain(string port, PortState s)
    {
        switch (s)
        {
            case PortState.Missing: return $"{port} is not on this computer. Plug in the modem, or choose its port.";
            case PortState.Denied:
                var g = _os == LocalOs.Linux ? _group(port) : null;
                return g is null or "root"
                    ? $"This account may not use the modem at {port}."
                    : $"This account may not use the modem at {port} yet. Run this once in a terminal, then log out and back in:\n\nsudo usermod -aG {g} {_user}";
            default: return ComPorts.Explain(port, s);
        }
    }

    /// <summary>Why this account cannot use the chosen port, or null (a port that is not plugged in is waited for).</summary>
    public string? Problem(string? port) =>
        !string.IsNullOrWhiteSpace(port) && Check(port) == PortState.Denied ? Explain(port.Trim(), PortState.Denied) : null;
}
