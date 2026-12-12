// Aether Card Manager, GPL-3.0-or-later.
// The modem's COM port before Start, with a fake port list and opener (never a real port): free, held by another
// program (the user's own netlink.py, never stopped), or not there.
using VibeMenuCardManager.Core.Online.Setup;

namespace VibeMenuCardManager.Tests.Online.Setup;

public class ComPortTests
{
    sealed class Opened : IDisposable { public bool Closed; public void Dispose() => Closed = true; }

    [Fact]
    public void A_port_that_opens_is_free_and_is_closed_at_once()
    {
        var o = new Opened();
        var c = new ComPorts(() => ["COM1", "COM3"], _ => o);
        Assert.Equal(PortState.Free, c.Check("COM3"));
        Assert.True(c.PortFree("COM3"));
        Assert.True(o.Closed);
    }

    [Fact]
    public void A_port_another_program_holds_is_busy()
    {
        var c = new ComPorts(() => ["COM3"], _ => throw new UnauthorizedAccessException("Access to the port 'COM3' is denied."));
        Assert.Equal(PortState.Busy, c.Check("COM3"));
        Assert.False(c.PortFree("COM3"));
        Assert.Contains("COM3", ComPorts.Explain("COM3", PortState.Busy));
    }

    [Fact]
    public void A_port_that_is_not_there_is_missing_and_never_opened()
    {
        bool tried = false;
        var c = new ComPorts(() => ["COM1"], _ => { tried = true; return new Opened(); });
        Assert.Equal(PortState.Missing, c.Check("COM3"));
        Assert.False(c.PortFree("COM3"));
        Assert.False(tried);
        Assert.Contains("COM3", ComPorts.Explain("COM3", PortState.Missing));
    }

    [Fact]
    public void The_port_name_is_matched_without_case()
    {
        var c = new ComPorts(() => ["COM3"], _ => new Opened());
        Assert.Equal(PortState.Free, c.Check("com3"));
    }

    [Fact]
    public void The_modem_is_found_on_the_first_free_port_that_answers_as_a_voice_modem()
    {
        var asked = new List<string>();
        var c = new ComPorts(() => ["COM1", "COM3", "COM4", "COM5"], p => p == "COM3" ? throw new UnauthorizedAccessException() : new Opened(),
                             probe: p => { asked.Add(p); return p is "COM4" or "COM5"; });
        Assert.Equal("COM4", c.DetectModem());
        Assert.Equal(["COM1", "COM4"], asked);                                     // a held port is never probed
        Assert.Null(new ComPorts(() => ["COM1"], _ => new Opened(), probe: _ => false).DetectModem());
    }
}
