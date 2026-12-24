// Aether Card Manager, GPL-3.0-or-later.
using VibeMenuCardManager.Core.Online.Setup;

namespace VibeMenuCardManager.Tests.Online.Setup;

public class LeftoverTunnelTests
{
    static readonly string Base = OperatingSystem.IsWindows() ? @"C:\Users\p\AppData\Local" : "/home/p/.local";
    static readonly string Root = Path.Combine(Base, "aether-netlink");
    static readonly string Cm = Path.Combine(Base, "Programs", "AetherCardManager", "AetherCardManager.exe");
    static readonly DateTime T = new(2026, 12, 23, 20, 0, 0, DateTimeKind.Utc);
    const int Self = 100;

    sealed class FakeTable(params ProcessFact[] all) : IProcessTable
    {
        public readonly List<ProcessFact> Running = [.. all];
        public readonly List<int> Ended = [];
        public HashSet<int> Stubborn = [];
        public bool Throws;
        public IReadOnlyList<ProcessFact> List() => [.. Running];
        public bool End(ProcessFact p)
        {
            if (Throws) throw new InvalidOperationException("no");
            if (Stubborn.Contains(p.Pid)) return false;
            Ended.Add(p.Pid);
            Running.RemoveAll(r => r.Pid == p.Pid);
            return true;
        }
    }

    static ProcessFact P(int pid, string? path) => new(pid, path, T);
    static ProcessFact Me => P(Self, Cm);
    static string In(params string[] parts) => Path.Combine([Root, .. parts]);

    [Fact]
    public void Only_processes_whose_program_file_is_inside_our_folder_are_ours()
    {
        var venv = P(1, In("venv", "Scripts", "python.exe"));
        var bundled = P(2, In("python", "python.exe"));
        var table = new FakeTable(Me, venv, bundled,
            P(3, Path.Combine(Base, "Programs", "Python", "Python312", "python.exe")),   // the player's own Python (their netlink.py)
            P(4, Path.Combine(Base, "aether-netlink-old", "python", "python.exe")),      // a folder that only starts the same
            P(5, Path.Combine(Base, "aether-sbhelper", "python.exe")),
            P(6, null),                                                                  // cannot be read: not ours
            P(7, "python.exe"));                                                         // a bare name: not ours
        var found = LeftoverTunnel.Find(Root, table, Self, Cm);
        Assert.Equal([venv, bundled], found.Ours);
        Assert.False(found.OtherCardManager);
    }

    [Fact]
    public void Clean_up_ends_ours_and_nothing_else()
    {
        var table = new FakeTable(Me, P(1, In("venv", "Scripts", "python.exe")), P(2, In("python", "python.exe")),
                                  P(3, Path.Combine(Base, "Programs", "Python", "Python312", "python.exe")), P(6, null));
        var r = LeftoverTunnel.CleanUp(Root, table, Self, Cm);
        Assert.Equal(new LeftoverCleanUp(2, 0, false), r);
        Assert.Equal([1, 2], table.Ended);
        Assert.Equal([Self, 3, 6], table.Running.Select(p => p.Pid));
    }

    [Fact]
    public void Nothing_is_ended_while_another_Card_Manager_is_open()
    {
        var table = new FakeTable(Me, P(200, OperatingSystem.IsWindows() ? Cm.ToUpperInvariant() : Cm), P(1, In("venv", "Scripts", "python.exe")));
        var r = LeftoverTunnel.CleanUp(Root, table, Self, Cm);
        Assert.Equal(new LeftoverCleanUp(0, 1, true), r);
        Assert.Empty(table.Ended);
    }

    [Fact]
    public void Nothing_is_ended_when_this_programs_own_file_is_not_known()
    {
        var table = new FakeTable(P(Self, null), P(1, In("venv", "Scripts", "python.exe")));
        Assert.Equal(new LeftoverCleanUp(0, 1, true), LeftoverTunnel.CleanUp(Root, table, Self, null));
        Assert.Empty(table.Ended);
    }

    [Fact]
    public void A_folder_that_is_not_named_aether_netlink_is_never_looked_in()
    {
        string other = Path.Combine(Base, "netlink");
        var table = new FakeTable(Me, P(1, Path.Combine(other, "venv", "Scripts", "python.exe")));
        Assert.Null(LeftoverTunnel.OurRoot(other));
        Assert.Null(LeftoverTunnel.OurRoot(""));
        Assert.Equal(Root, LeftoverTunnel.OurRoot(Root + Path.DirectorySeparatorChar));
        Assert.Equal(new LeftoverCleanUp(0, 0, false), LeftoverTunnel.CleanUp(other, table, Self, Cm));
        Assert.Empty(table.Ended);
    }

    [Fact]
    public void This_process_is_never_ended_even_when_it_runs_from_inside_the_folder()
    {
        string here = In("python", "python.exe");
        var table = new FakeTable(P(Self, here), P(1, In("venv", "Scripts", "python.exe")));
        var found = LeftoverTunnel.Find(Root, table, Self, Path.Combine(Base, "elsewhere.exe"));
        Assert.Equal([1], found.Ours.Select(p => p.Pid));
    }

    [Fact]
    public void One_that_does_not_end_is_counted_as_left_and_a_failing_table_never_throws()
    {
        var table = new FakeTable(Me, P(1, In("venv", "Scripts", "python.exe")), P(2, In("python", "python.exe"))) { Stubborn = [2] };
        Assert.Equal(new LeftoverCleanUp(1, 1, false), LeftoverTunnel.CleanUp(Root, table, Self, Cm));
        var bad = new FakeTable(Me, P(1, In("venv", "Scripts", "python.exe"))) { Throws = true };
        Assert.Equal(new LeftoverCleanUp(0, 1, false), LeftoverTunnel.CleanUp(Root, bad, Self, Cm));
    }

    [Fact]
    public void The_real_table_lists_this_process_with_its_file_and_refuses_a_process_that_is_not_the_one_listed()
    {
        var table = new SystemProcessTable();
        var me = table.List().Single(p => p.Pid == Environment.ProcessId);
        Assert.Equal(Environment.ProcessPath, me.Path, ignoreCase: true);
        Assert.NotNull(me.StartedUtc);
        // the same id with another start time (the id was reused) or without a file: never ended
        Assert.False(table.End(me with { StartedUtc = me.StartedUtc!.Value.AddSeconds(-90) }));
        Assert.False(table.End(me with { Path = null }));
        Assert.False(table.End(me with { Path = me.Path + ".other" }));
    }
}
