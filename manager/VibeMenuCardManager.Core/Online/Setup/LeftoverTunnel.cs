// Aether Card Manager, GPL-3.0-or-later.
// Ends a helper or tunnel that an earlier Card Manager left running. Only programs inside our own folder count, never any by name.
using System.ComponentModel;
using System.Diagnostics;

namespace VibeMenuCardManager.Core.Online.Setup;

/// <summary>A running process; Path is null when it cannot be read.</summary>
public sealed record ProcessFact(int Pid, string? Path, DateTime? StartedUtc);

public interface IProcessTable
{
    IReadOnlyList<ProcessFact> List();
    /// <summary>Ends a process and those it started, but only while it is still the same program with the same start time,
    /// as ids are used again. True when it is gone.</summary>
    bool End(ProcessFact p);
}

/// <param name="Ours">The processes left over.</param>
/// <param name="OtherCardManager">Another Card Manager is open: they may be its own, so nothing is ended.</param>
public sealed record LeftoverFound(IReadOnlyList<ProcessFact> Ours, bool OtherCardManager)
{
    public bool Any => Ours.Count > 0;
}

/// <param name="Left">How many are still running.</param>
public sealed record LeftoverCleanUp(int Ended, int Left, bool OtherCardManager);

public static class LeftoverTunnel
{
    static StringComparison PathCompare => OperatingSystem.IsWindows() ? StringComparison.OrdinalIgnoreCase : StringComparison.Ordinal;

    /// <summary>`root` as a full path when it is a folder called aether-netlink, else null: no other folder is ever
    /// searched.</summary>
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

    /// <summary>The processes that run from inside `root`. When `selfPath` is null, any of them may be another Card
    /// Manager's.</summary>
    public static LeftoverFound Find(string root, IProcessTable table, int selfPid, string? selfPath)
    {
        if (OurRoot(root) is not string our) return new([], false);
        var all = table.List();
        var ours = all.Where(p => p.Pid != selfPid && Inside(p.Path, our)).ToList();
        bool other = selfPath == null || all.Any(p => p.Pid != selfPid && p.Path != null && string.Equals(p.Path, selfPath, PathCompare));
        return new(ours, other);
    }

    /// <summary>Ends them, unless another Card Manager is open. Never throws.</summary>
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

    /// <summary>The same for this PC.</summary>
    public static LeftoverCleanUp CleanUp() =>
        CleanUp(OwnTunnel.DefaultRoot, new SystemProcessTable(), Environment.ProcessId, Environment.ProcessPath);

    /// <summary>What is left running on this PC; ends nothing.</summary>
    public static LeftoverFound Find() =>
        Find(OwnTunnel.DefaultRoot, new SystemProcessTable(), Environment.ProcessId, Environment.ProcessPath);
}

/// <summary>This PC's processes. One that cannot be read is listed without its program, so it never counts as ours.</summary>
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
