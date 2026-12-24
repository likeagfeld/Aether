// Aether Card Manager, GPL-3.0-or-later.
// A helper or tunnel left running by an earlier Card Manager (it crashed, or was closed with "Keep running"): the
// supervisor's children outlive it, keep the helper's port and the modem's COM port, and no later Card Manager can
// stop them. This finds them and can end them.
// A process is ours only when its program file lies inside Aether's own tunnel folder (the folder named
// aether-netlink that OwnTunnel installs into: its python\python.exe and venv\Scripts\python.exe). Never by name: a
// python.exe anywhere else, the player's own netlink.py included, is never listed and never ended. A process whose
// program file cannot be read is not ours. While another Card Manager is open nothing is ended: the processes may be
// that one's, at work.
using System.ComponentModel;
using System.Diagnostics;

namespace VibeMenuCardManager.Core.Online.Setup;

/// <summary>A running process: its id, its program file (null when it cannot be read) and when it started.</summary>
public sealed record ProcessFact(int Pid, string? Path, DateTime? StartedUtc);

public interface IProcessTable
{
    IReadOnlyList<ProcessFact> List();
    /// <summary>Ends `p` and the processes it started, when it is still the process listed (the same program file and
    /// start time, so never a new process that got its id). True when it is gone.</summary>
    bool End(ProcessFact p);
}

/// <param name="Ours">The leftover processes, by program file inside our folder.</param>
/// <param name="OtherCardManager">Another Card Manager is open: they may be its own, so nothing is ended.</param>
public sealed record LeftoverFound(IReadOnlyList<ProcessFact> Ours, bool OtherCardManager)
{
    public bool Any => Ours.Count > 0;
}

/// <param name="Ended">How many were ended.</param>
/// <param name="Left">How many are still there (another Card Manager is open, or they did not end).</param>
public sealed record LeftoverCleanUp(int Ended, int Left, bool OtherCardManager);

public static class LeftoverTunnel
{
    static StringComparison PathCompare => OperatingSystem.IsWindows() ? StringComparison.OrdinalIgnoreCase : StringComparison.Ordinal;

    /// <summary>`root` as a full path when it is a folder named aether-netlink (the same rule as OwnTunnel.UninstallAsync),
    /// else null: nothing is ever looked for in any other folder.</summary>
    public static string? OurRoot(string root)
    {
        if (string.IsNullOrWhiteSpace(root)) return null;
        string full;
        try { full = Path.TrimEndingDirectorySeparator(Path.GetFullPath(root)); }
        catch (Exception e) when (e is ArgumentException or NotSupportedException or PathTooLongException) { return null; }
        return string.Equals(Path.GetFileName(full), "aether-netlink", StringComparison.OrdinalIgnoreCase) ? full : null;
    }

    static bool Inside(string? path, string root)
    {
        if (string.IsNullOrEmpty(path)) return false;
        string full;
        try { full = Path.GetFullPath(path); }
        catch (Exception e) when (e is ArgumentException or NotSupportedException or PathTooLongException) { return false; }
        return full.StartsWith(root + Path.DirectorySeparatorChar, PathCompare);
    }

    /// <summary>The processes running from inside `root`, and whether another Card Manager (the same program file as
    /// this one, another process) is open. `selfPath` null: this process's program file is not known, so any leftover
    /// counts as possibly another Card Manager's.</summary>
    public static LeftoverFound Find(string root, IProcessTable table, int selfPid, string? selfPath)
    {
        if (OurRoot(root) is not string our) return new([], false);
        var all = table.List();
        var ours = all.Where(p => p.Pid != selfPid && Inside(p.Path, our)).ToList();
        bool other = selfPath == null || all.Any(p => p.Pid != selfPid && p.Path != null && string.Equals(p.Path, selfPath, PathCompare));
        return new(ours, other);
    }

    /// <summary>Ends the leftover processes of `root`, unless another Card Manager is open. Never throws.</summary>
    public static LeftoverCleanUp CleanUp(string root, IProcessTable table, int selfPid, string? selfPath)
    {
        LeftoverFound found;
        try { found = Find(root, table, selfPid, selfPath); }
        catch (Exception) { return new(0, 0, false); }
        if (!found.Any || found.OtherCardManager) return new(0, found.Ours.Count, found.OtherCardManager);
        int ended = 0;
        foreach (var p in found.Ours)
        {
            try { if (table.End(p)) ended++; }
            catch (Exception) { }
        }
        return new(ended, found.Ours.Count - ended, false);
    }

    /// <summary>For this PC and this running Card Manager: OwnTunnel.DefaultRoot's leftovers, ended.</summary>
    public static LeftoverCleanUp CleanUp() =>
        CleanUp(OwnTunnel.DefaultRoot, new SystemProcessTable(), Environment.ProcessId, Environment.ProcessPath);

    /// <summary>For this PC: what is left running (nothing is ended).</summary>
    public static LeftoverFound Find() =>
        Find(OwnTunnel.DefaultRoot, new SystemProcessTable(), Environment.ProcessId, Environment.ProcessPath);
}

/// <summary>This PC's processes. One whose program file or start time cannot be read (another user's, a system one)
/// is listed without them, so it is never ours.</summary>
public sealed class SystemProcessTable : IProcessTable
{
    static ProcessFact Fact(Process p)
    {
        string? path = null;
        DateTime? started = null;
        try { path = p.MainModule?.FileName; started = p.StartTime.ToUniversalTime(); }
        catch (Exception e) when (e is Win32Exception or InvalidOperationException or NotSupportedException) { }
        return new(p.Id, path, started);
    }

    public IReadOnlyList<ProcessFact> List()
    {
        var list = new List<ProcessFact>();
        foreach (var p in Process.GetProcesses())
            using (p) list.Add(Fact(p));
        return list;
    }

    public bool End(ProcessFact want)
    {
        if (want.Path == null || want.StartedUtc == null) return false;
        Process p;
        try { p = Process.GetProcessById(want.Pid); }
        catch (ArgumentException) { return true; }                  // gone already
        using (p)
        {
            var now = Fact(p);
            if (now.Path == null) return p.HasExitedSafely();
            if (!string.Equals(now.Path, want.Path, StringComparison.OrdinalIgnoreCase) || now.StartedUtc != want.StartedUtc) return false;
            try
            {
                p.Kill(entireProcessTree: true);
                return p.WaitForExit(5000);
            }
            catch (InvalidOperationException) { return true; }      // it ended by itself
            catch (Exception e) when (e is Win32Exception or NotSupportedException or AggregateException) { return false; }
        }
    }
}

static class ProcessSafely
{
    public static bool HasExitedSafely(this Process p)
    {
        try { return p.HasExited; }
        catch (Exception e) when (e is Win32Exception or InvalidOperationException or NotSupportedException) { return false; }
    }
}
