// Aether Card Manager, GPL-3.0-or-later.
// The adapter window's work: it searches from the moment the window opens until it closes, connects by itself, and carries one
// install or one way back through to the end. The window only draws its AdapterView.
using System.Collections.Concurrent;
using System.Diagnostics;

namespace VibeMenuCardManager.Core.Adapter;

public enum AdapterStep
{
    NoBluetooth, Searching, Choose, Connecting, Refused, Ready, Sending, Starting, Loading, GoingBack, Back, Installed, Failed,
}

public sealed record AdapterChoice(ulong Id, string Text);

/// <summary>What the window shows: what was found, the one thing to do next, and the button, if there is one. Adapter and Host say whom Install
/// and "Put BlueRetro back" are for.</summary>
public sealed record AdapterView(AdapterStep Step, string Line, string Next = "", string? Button = null, double? Progress = null, bool AskWifi = false,
                                 bool CanGoBack = false, string? Page = null, IReadOnlyList<AdapterChoice>? Choices = null, string Details = "", string WayHome = "", ulong Adapter = 0, string Host = "");

/// <summary>How long things may take. The tests use short ones.</summary>
public sealed record AdapterTimes
{
    /// <summary>A BlueRetro announces itself ten times a second; unheard this long, it is off or out of reach.</summary>
    public TimeSpan Gone { get; init; } = TimeSpan.FromSeconds(10);
    public TimeSpan Look { get; init; } = TimeSpan.FromMilliseconds(100);
    public TimeSpan Connect { get; init; } = TimeSpan.FromSeconds(12);
    public TimeSpan Answer { get; init; } = TimeSpan.FromSeconds(10);
    /// <summary>The start of an update: BlueRetro erases 1 MB before it answers.</summary>
    public TimeSpan Erase { get; init; } = TimeSpan.FromSeconds(30);
    /// <summary>After the last byte: BlueRetro restarts within a second or two, unless it refused the file.</summary>
    public TimeSpan Restart { get; init; } = TimeSpan.FromSeconds(8);
    /// <summary>From the restart until the adapter is on the player's WiFi.</summary>
    public TimeSpan Home { get; init; } = TimeSpan.FromSeconds(90);
    /// <summary>From the order to start the full firmware until it must be on the network. The longest good start measured took 18 s until the
    /// firmware counted it as good (emulator, three at once); joining the WiFi comes on top. Before this is over nobody is told to switch off.</summary>
    public TimeSpan FullStart { get; init; } = TimeSpan.FromSeconds(120);
    public TimeSpan Poll { get; init; } = TimeSpan.FromSeconds(1);
    public TimeSpan NetLook { get; init; } = TimeSpan.FromSeconds(4);
    public TimeSpan Hint { get; init; } = TimeSpan.FromSeconds(20);
}

public sealed class AdapterSession(IBlueRetroRadio air, IAdapterNet lan, DoorFile? door, bool installOpen, AdapterTimes? times = null, Action<string>? log = null,
                                   FullFirmware? full = null, OneAdapter? one = null)
{
    // a set for one adapter that came here without its address fits none
    readonly OneAdapter? _one = one ?? OneAdapter.For(full, null);
    readonly IBlueRetroRadio radio = (one ?? OneAdapter.For(full, null)) is { } only ? new OnlyOne(air, only) : air;
    readonly IAdapterNet net = (one ?? OneAdapter.For(full, null)) is { } own ? new OnlyOneNet(lan, own) : lan;
    const int Piece = 244;      // what BlueRetro's own web page sends in one write
    readonly AdapterTimes _t = times ?? new();
    readonly WayHome? _way = full == null ? null : WayHome.For(full.Project);
    /// <summary>Shown from before the install until it is done, and whenever the adapter doesn't answer.</summary>
    string Way => installOpen && door != null ? _way?.Text ?? "" : "";
    /// <summary>BlueRetro clears its settings with it (30 s); the first program and the full one take 15 s or more, the full one only hands over to the first.</summary>
    public const string Button = "The adapter's button helps only while a program is running on it: hold it for 30 seconds, then let go. If Aether was running, wait a minute and do it once more. If BlueRetro was running, its settings and paired controllers are cleared.";
    bool _installed;
    ulong? _mine;       // the one that was installed on, as Bluetooth knows it
    readonly ConcurrentDictionary<ulong, (Heard H, long At)> _heard = new();
    readonly object _lock = new();
    ulong? _chosen;
    (ulong Adapter, HomeWifi Wifi)? _install;
    bool _back, _again;
    readonly HashSet<string> _strangers = [];   // adapters of ours that were on the network while this one still ran BlueRetro
    string? _at;        // where the one installed on here is on the network
    string _backAt = "";  // the adapter "Put BlueRetro back" was pressed for
    bool _going;        // "Put BlueRetro back" was pressed and is not taken up yet: nothing else is shown until then
    readonly object _show = new();
    TaskCompletionSource _poke = New();
    volatile AdapterState? _onNet;

    public AdapterView View { get; private set; } = new(AdapterStep.Searching, "Looking for your adapter…");
    /// <summary>May come from any thread.</summary>
    public event Action<AdapterView>? Changed;     // raised under _show: a handler must not wait for the window

    static TaskCompletionSource New() => new(TaskCreationOptions.RunContinuationsAsynchronously);
    void Show(AdapterView v)
    {
        lock (_show)
        {
            if (_going || v == View) return;
            View = v;
            Changed?.Invoke(v);
        }
    }
    void Log(string s) => log?.Invoke(s);
    void Poke() { lock (_lock) _poke.TrySetResult(); }

    /// <summary>The player's answers. Each is kept until the session can act on it. A button that isn't shown can't be pressed, and a press takes its
    /// button away at once: the adapter may need seconds to answer, and a second press would be carried out later.
    /// A press is for the adapter on the page the player saw, and for no other one.</summary>
    public void Choose(ulong id) { _chosen = id; Poke(); }
    public void Install(HomeWifi wifi, AdapterView? seen = null)
    {
        lock (_show)
        {
            if (!View.AskWifi) return;
            lock (_lock) _install = ((seen ?? View).Adapter, wifi);
        }
        Poke();
    }
    public void GoBack(AdapterView? seen = null)
    {
        lock (_show)
        {
            if (!View.CanGoBack) return;
            _backAt = (seen ?? View).Host;
            Show(GoingBack);
            _going = _back = true;
        }
        Poke();
    }
    public void Again()
    {
        lock (_show)
        {
            if (View.Button == null || View.AskWifi) return;
            Show(new(AdapterStep.Searching, "Looking for your adapter…"));
            _again = true;
        }
        Poke();
    }
    static readonly AdapterView GoingBack = new(AdapterStep.GoingBack, "Putting BlueRetro back…", "Leave the Saturn on.");
    /// <summary>Back at the first question: what was asked for and not begun is dropped.</summary>
    public void Forget() { lock (_lock) _install = null; _going = _back = false; }

    /// <summary>Waits, but at most until something was heard, lost or pressed.</summary>
    async Task Pause(TimeSpan t, CancellationToken ct)
    {
        Task p;
        lock (_lock) p = _poke.Task;
        await Task.WhenAny(p, Task.Delay(t, ct));
        lock (_lock) if (_poke.Task.IsCompleted) _poke = New();
        ct.ThrowIfCancellationRequested();
    }

    List<Heard> InReach()
    {
        long now = Stopwatch.GetTimestamp();
        return [.. _heard.Values.Where(x => Stopwatch.GetElapsedTime(x.At, now) < _t.Gone).Select(x => x.H).OrderByDescending(h => h.Signal)];
    }

    void OnFound(Heard h)
    {
        bool isNew = !_heard.TryGetValue(h.Id, out var old) || Stopwatch.GetElapsedTime(old.At) >= _t.Gone;
        _heard[h.Id] = (h, Stopwatch.GetTimestamp());
        if (isNew) Poke();
    }

    /// <summary>Runs until the window closes. Nothing that goes wrong inside ends it.</summary>
    public async Task Run(CancellationToken ct)
    {
        radio.Found += OnFound;
        using var stop = CancellationTokenSource.CreateLinkedTokenSource(ct);
        var netLook = LookOnNet(stop.Token);
        try
        {
            while (!ct.IsCancellationRequested)
            {
                try { await Once(ct); }
                catch (LinkLostException e) { Log("adapter: " + e.Message); }
                catch (Exception e) when (!ct.IsCancellationRequested) { Log("adapter: " + e); await Task.Delay(_t.Look, ct); }
            }
        }
        catch (OperationCanceledException) { }
        finally
        {
            radio.Found -= OnFound;
            radio.Quiet();
            await stop.CancelAsync();
            try { await netLook; } catch (OperationCanceledException) { }
        }
    }

    bool _lookNet = true;
    async Task LookOnNet(CancellationToken ct)
    {
        while (!ct.IsCancellationRequested)
        {
            if (_lookNet && _onNet is not { Door: false })
                try { var s = await net.Find(ct); if (_lookNet && s != _onNet) { _onNet = s; Poke(); } }
                catch (Exception e) when (!ct.IsCancellationRequested) { Log("adapter on the network: " + e.Message); }
            await Task.Delay(_t.NetLook, ct);
        }
    }

    readonly Stopwatch _searching = Stopwatch.StartNew();

    /// <summary>One round: find, connect, and what the player asks for.</summary>
    async Task Once(CancellationToken ct)
    {
        var state = await radio.State(ct);
        if (state == RadioState.On) radio.Listen();
        if (_onNet is { } s && InReach().Count == 0) { await OnNetwork(s, ct); return; }
        if (state != RadioState.On) { Show(NoRadio(state)); await Pause(_t.Poll, ct); return; }
        var all = InReach();
        if (all.Count == 0)
        {
            Show(_searching.Elapsed < _t.Hint ? Searching : Searching with { Next = "Switch the Saturn on with the adapter in it. If a controller is connected to the adapter, switch the controller off: BlueRetro can't be found while one is connected.", WayHome = Way });
            await Pause(_t.Look, ct);
            return;
        }
        _searching.Restart();
        if (all.Count == 1 && _chosen != null && all[0].Id != _chosen) _chosen = null;
        if (all.Count > 1 && all.All(h => h.Id != _chosen))
        {
            _chosen = null;
            Show(new(AdapterStep.Choose, $"{all.Count} BlueRetro adapters are switched on.", "Choose yours, or switch the others off.", Choices: Listed(all)));
            await Pause(_t.Look, ct);
            return;
        }
        await With(all.Count == 1 ? all[0] : all.First(h => h.Id == _chosen), ct);
    }

    static readonly AdapterView Searching = new(AdapterStep.Searching, "Looking for your adapter…", "Switch the Saturn on with the adapter in it.");

    static AdapterView NoRadio(RadioState s) => s switch
    {
        RadioState.Off => new(AdapterStep.NoBluetooth, "Bluetooth is off.", "Turn Bluetooth on in Windows. This window goes on by itself."),
        RadioState.NotWindows => new(AdapterStep.NoBluetooth, "Installing over Bluetooth needs a Windows PC.", "An adapter that is already on your WiFi shows up here on any computer."),
        _ => new(AdapterStep.NoBluetooth, "This PC has no Bluetooth.", "Use a PC that has it, or plug in a USB Bluetooth stick."),
    };

    // the order must not jump while the player reads: by number, with the nearest one marked
    static List<AdapterChoice> Listed(List<Heard> all) => [.. all.OrderBy(h => h.Id).Select(h => new AdapterChoice(h.Id,
        $"{h.Name}, number {(h.Id >> 8) & 0xFF:X2}{h.Id & 0xFF:X2}{(h.Id == all[0].Id ? " (nearest)" : "")}"))];

    async Task<T> Limit<T>(TimeSpan t, string what, Func<CancellationToken, Task<T>> f, CancellationToken ct)
    {
        using var c = CancellationTokenSource.CreateLinkedTokenSource(ct);
        c.CancelAfter(t);
        try { return await f(c.Token).WaitAsync(c.Token); }
        catch (OperationCanceledException) when (!ct.IsCancellationRequested) { throw new LinkLostException(what + ": no answer"); }
    }
    Task Limit(TimeSpan t, string what, Func<CancellationToken, Task> f, CancellationToken ct) => Limit(t, what, async c => { await f(c); return 0; }, ct);

    static readonly AdapterView Connecting = new(AdapterStep.Connecting, "Connecting…");

    async Task<(IBlueRetroLink, BlueRetroSelf)> Reach(Heard h, CancellationToken ct)
    {
        radio.Quiet();      // many PCs connect badly while they listen
        IBlueRetroLink? link = null;
        try
        {
            link = await Limit(_t.Connect, "connecting", c => radio.Connect(h.Id, c), ct);
            string v = BlueRetroRules.Text(await Limit(_t.Answer, "version", c => link.Read(BlueRetroService.Version, c), ct));
            string a = BlueRetroRules.AddressText(await Limit(_t.Answer, "address", c => link.Read(BlueRetroService.Address, c), ct)), n = "";
            if (BlueRetroRules.TellsName(v))
            {
                await Limit(_t.Answer, "name", c => link.Write(BlueRetroService.Command, new[] { BlueRetroService.GetName }, c), ct);
                n = BlueRetroRules.Text(await Limit(_t.Answer, "name", c => link.Read(BlueRetroService.Command, c), ct));
            }
            if (v == "" || a == "") throw new LinkLostException("the adapter said nothing about itself");
            _heard[h.Id] = (h, Stopwatch.GetTimestamp());
            return (link, new(v, n, a));
        }
        catch { if (link != null) await link.DisposeAsync(); throw; }
        finally { radio.Listen(); }
    }

    async Task With(Heard h, CancellationToken ct)
    {
        if (_one != null && !_one.Is(h.Id)) { await NotThisOne(h.Name, "", ct); return; }
        lock (_show)        // the page is gone: what was pressed on it and not begun is asked for again
        {
            _going = _back = false;
            lock (_lock) _install = null;
            Show(Connecting);
        }
        var (link, self) = await Reach(h, ct);
        await using var closing = link;
        Log($"adapter: connected to BlueRetro {self.Version}");
        string details = $"BlueRetro {self.Version}\nBluetooth address {self.Address}";
        if (_one != null && !_one.Is(self)) { await NotThisOne($"BlueRetro {self.Short}", details, ct); return; }
        var no = BlueRetroRules.Refuse(self) ?? (door == null || !installOpen ? "Installing over Bluetooth isn't open yet. It comes with an update of this app." : null)
                 ?? (_way == null ? "This Card Manager doesn't know the firmware it came with, so it can't be installed." : null);
        while (link.Up)
        {
            _heard[h.Id] = (h, Stopwatch.GetTimestamp());       // connected, it no longer announces itself
            (ulong Adapter, HomeWifi Wifi)? pressed;
            lock (_lock) { pressed = _install; _install = null; }
            if (InReach().Count > 1 && _chosen != h.Id) return;     // a second one came up: ask. Looked at after the press is taken, or one that came up just before it is missed
            if (no != null)
                Show(new(AdapterStep.Refused, $"Found your adapter: BlueRetro {self.Short}.", no, Details: details));
            else
            {
                if (pressed is { } p) { await InstallOn(link, h, self, p.Wifi, p.Adapter, ct); return; }
                Show(new(AdapterStep.Ready, $"Found your adapter: BlueRetro {self.Short}.", "Enter your WiFi, then press Install. BlueRetro stays on the adapter, so you can go back." + (_one == null ? "\n" + Button : ""),
                         "Install", AskWifi: true, CanGoBack: false, Details: details, WayHome: Way, Adapter: h.Id));
            }
            await Pause(_t.Look, ct);
        }
    }

    async Task NotThisOne(string name, string details, CancellationToken ct)
    {
        lock (_show)
        {
            _going = _back = false;
            lock (_lock) _install = null;
            Show(new(AdapterStep.Refused, $"Found an adapter: {name}.", _one!.Refusal, Details: details));
        }
        await Pause(_t.Poll, ct);
    }

    /// <summary>Sends the first program, as often as it takes. BlueRetro starts it only when all of it arrived whole; until then
    /// nothing has changed for the player.</summary>
    async Task InstallOn(IBlueRetroLink first, Heard h, BlueRetroSelf self, HomeWifi wifi, ulong adapter, CancellationToken ct)
    {
        byte[] file = door!.With(wifi);
        IBlueRetroLink? link = first;
        int refused = 0;
        _strangers.Clear();
        _lookNet = _back = false; _onNet = null;
        try
        {
            for (int tries = 0; ; )
            {
                try
                {
                    if (link == null)
                    {
                        Show(Sending(0, tries));
                        if (InReach().All(x => x.Id != h.Id)) { radio.Listen(); await Pause(_t.Look, ct); continue; }
                        (link, var now) = await Reach(h, ct);
                        if (now != self) { await UntilAgain(new(AdapterStep.Failed, "This is another adapter than before.", "Nothing was installed.", "Look again"), ct); return; }
                    }
                    if (link.Id != adapter) { Log("adapter: Install was pressed for another one"); return; }       // whatever led here: nothing is written to it
                    if (await Send(link, file, tries, ct)) break;
                    if (++refused >= 3)
                    {
                        await UntilAgain(new(AdapterStep.Failed, "The adapter didn't take the file.", "Nothing was changed: BlueRetro is still there. Switch the Saturn off and on, then try again.", "Try again"), ct);
                        return;
                    }
                    tries++;
                }
                catch (LinkLostException e)
                {
                    Log("adapter: " + e.Message);
                    if (link != null) { await link.DisposeAsync(); link = null; tries++; }
                }
            }
            if (link != first) await link!.DisposeAsync();
            await Follow(h, ct);
        }
        finally { Array.Clear(file); _lookNet = true; }
    }

    AdapterView Sending(double p, int tries) =>
        new(AdapterStep.Sending, "Step 1 of 2: sending…", tries == 0 ? "Leave the Saturn on." : "The connection broke off, so it's starting again. Leave the Saturn on, near this PC.", Progress: p, WayHome: Way);

    /// <summary>True when the adapter restarted into what was sent; false when it refused it and still runs BlueRetro.</summary>
    async Task<bool> Send(IBlueRetroLink link, byte[] file, int tries, CancellationToken ct)
    {
        radio.Quiet();
        Show(Sending(0, tries));
        Task Say(byte b, TimeSpan t) => Limit(t, "command " + b.ToString("x2"), c => link.Write(BlueRetroService.Command, new[] { b }, c), ct);
        await Say(BlueRetroService.UpdateAbort, _t.Answer);     // one that broke off before may still be open
        await Say(BlueRetroService.UpdateStart, _t.Erase);
        int size = Math.Min(Piece, link.MaxWrite), shown = 0;
        using var sent = new CancellationTokenSource();
        var look = Strangers(sent.Token, ct);
        try
        {
            for (int at = 0; at < file.Length; at += size)
            {
                var part = file.AsMemory(at, Math.Min(size, file.Length - at));
                await Limit(_t.Answer, "sending", c => link.Write(BlueRetroService.Firmware, part, c), ct);
                int p = (int)(200L * (at + part.Length) / file.Length);
                if (p != shown) { shown = p; Show(Sending(p / 200.0, tries)); }
            }
        }
        finally { await sent.CancelAsync(); await look; }       // done before the adapter restarts, or it would be taken for a stranger itself
        if (!link.Up) throw new LinkLostException("gone before the end");
        Show(new(AdapterStep.Starting, "The adapter is starting…", "Leave the Saturn on.", WayHome: Way));
        try { await Say(BlueRetroService.UpdateEnd, _t.Answer); }
        catch (LinkLostException) { return true; }              // gone before it could answer: Follow sees which of the two it is
        for (var sw = Stopwatch.StartNew(); sw.Elapsed < _t.Restart;) { if (!link.Up) return true; await Task.Delay(_t.Look, ct); }
        try { await Say(BlueRetroService.UpdateAbort, _t.Answer); } catch (LinkLostException) { return true; }
        return false;
    }

    /// <summary>While this adapter still runs BlueRetro, an adapter of ours on the network is another one: nothing of this install is for it.</summary>
    async Task Strangers(CancellationToken sent, CancellationToken ct)
    {
        for (; ; )
        {
            AdapterState? s = null;
            try { s = await net.Find(ct, _strangers); }
            catch (Exception e) when (!ct.IsCancellationRequested) { Log("adapter on the network: " + e.Message); }
            if (s != null) { _strangers.Add(s.Host); continue; }
            if (sent.IsCancellationRequested) return;
            await Task.WhenAny(Task.Delay(_t.NetLook, ct), Task.Delay(Timeout.Infinite, sent));
            ct.ThrowIfCancellationRequested();
        }
    }

    /// <summary>After the restart: our program on the player's WiFi, or BlueRetro again.</summary>
    async Task Follow(Heard h, CancellationToken ct)
    {
        _heard.TryRemove(h.Id, out _);
        _mine = h.Id;
        radio.Listen();
        for (var sw = Stopwatch.StartNew(); ; )
        {
            if (await net.Find(ct, _strangers) is { } s) { _onNet = s; _at = s.Host; await OnNetwork(s, ct, loading: true); return; }
            if (InReach().Any(x => x.Id == h.Id))
            {
                await UntilAgain(new(AdapterStep.Failed, "BlueRetro is back.", "Most likely this adapter was updated before. Hold its button for 30 seconds, let go, then install again. That clears the paired controllers. If the same happens again, this adapter can't be used yet.", "Try again"), ct);
                return;
            }
            Show(sw.Elapsed < _t.Home
                ? new(AdapterStep.Starting, "The adapter is joining your WiFi…", "Leave the Saturn on.", WayHome: Way)
                : new(AdapterStep.Starting, "The adapter isn't on your WiFi yet.", "The WiFi name or password may be wrong. Join the WiFi \"Aether-Setup\" with this PC or a phone and enter it there. This window goes on by itself.", WayHome: Way));
            await Pause(_t.Poll, ct);
        }
    }

    /// <summary>Shows it and waits for the button. A press counts from the moment the sentence is there.</summary>
    async Task UntilAgain(AdapterView v, CancellationToken ct)
    {
        _again = _going = false; radio.Listen();
        Show(v);
        while (!_again) await Pause(_t.Poll, ct);
        _again = false;
    }

    /// <summary>BlueRetro of this adapter is heard. Without its number (the window was opened later) any counts, but only when the adapter has been silent for a while.</summary>
    bool BlueRetroHere(bool silent) => InReach().Any(h => _mine is { } m ? h.Id == m : silent);

    /// <summary>What the adapter answers, or null as soon as its BlueRetro is heard: a question nobody answers takes seconds, a file minutes.</summary>
    async Task<T?> AskOrHear<T>(Func<CancellationToken, Task<T?>> ask, CancellationToken ct, bool untilBack = false) where T : class
    {
        using var stop = CancellationTokenSource.CreateLinkedTokenSource(ct);
        var t = ask(stop.Token);
        while (!t.IsCompleted && !BlueRetroHere(false) && !(untilBack && _back)) await Task.WhenAny(t, Task.Delay(_t.Look, ct));
        if (!t.IsCompleted) await stop.CancelAsync();
        try { return await t; }
        catch (OperationCanceledException) when (!ct.IsCancellationRequested) { return null; }
    }

    static string PageOf(AdapterState s) => $"http://{s.Host}/";

    /// <summary>An adapter with our firmware, or on the way to it, on this network.</summary>
    async Task OnNetwork(AdapterState s, CancellationToken ct, bool loading = false)
    {
        string host = s.Host;
        int silent = 0;
        bool asked = false, goOn = false;
        string wanted = "";                     // the version that was told to start,
        Stopwatch? started = null, gone = null; // since when, and since when nothing answers
        _lookNet = false;
        try
        {
            for (AdapterState? now = s; ; now = loading ? await AskOrHear(c => net.Ask(host, c), ct) : await net.Ask(host, ct))
            {
                if (now == null)
                {
                    if (loading && BlueRetroHere(silent > 5))
                    {
                        await UntilAgain(new(AdapterStep.Failed, "BlueRetro is back.", started != null ? "The new firmware didn't start. Press Try again to install it once more." : "The install was interrupted. Press Try again.", "Try again"), ct);
                        _back = false; _onNet = null;
                        return;
                    }
                    gone ??= Stopwatch.StartNew();
                    silent++;
                    if (_back && silent > 1) { await NotBack(NoAnswer, s.Door, ct); return; }
                    if (loading ? started == null && gone.Elapsed > _t.FullStart : silent > 5) { _onNet = null; return; }
                    if (started?.Elapsed > _t.FullStart) Show(NotThere);
                    // a new address after the restart. One that would be told something without a press is not taken for it
                    if (started != null && silent % 3 == 0 && await AskOrHear(c => net.Find(c, _strangers), ct) is { } moved and not { Door: true, FailedStarts: false }) host = _at = moved.Host;
                    await Pause(_t.Poll, ct);
                    continue;
                }
                silent = 0; gone = null;
                s = now;
                if (_back && (now.Door || now.CanGoBack)) { _going = _back = false; await Return(now, ct); return; }
                _going = _back = false;
                if (_again && now.Door) goOn = true;
                string details = $"Address {host}\nVersion {now.Version}";
                if (!now.Door)
                {
                    _again = false;
                    if (started != null && wanted != "" && now.Version != wanted)
                    {
                        await UntilAgain(new(AdapterStep.Failed, "The new firmware didn't start.", $"Version {now.Version} runs on the adapter, as before. Press Look again.", "Look again", Details: details), ct);
                        _onNet = null;
                        return;
                    }
                    Show(new(AdapterStep.Installed, $"Your adapter is ready (version {now.Version}).", now.Update == "" ? "You can play. Its settings are on its own page."
                                 : now.OwnUpdates ? $"Version {now.Update} is out. The adapter installs it by itself when nobody plays."
                                 : $"You can play. Version {now.Update} is out. To get it, put BlueRetro back, then install again with the newest Card Manager.",
                             "Look again", CanGoBack: now.CanGoBack, Page: PageOf(now), Details: details, WayHome: _installed ? Way : "", Host: host));
                    loading = false;
                    // somebody may be playing over it: it is not asked again until the player wants something
                    while (!_again && !_back && InReach().Count == 0) await Pause(_t.Poll, ct);
                    if (_back) continue;
                    if (_again) { _again = false; _onNet = null; }
                    return;
                }
                else if (!now.Ok)
                    Show(new(AdapterStep.Failed, "The adapter can't use our firmware.", "BlueRetro comes back by itself. The reason: " + now.Why.TrimEnd('.') + ".", CanGoBack: true, Details: details, Host: host));
                else if (full != null && _way == null)
                    Show(new(AdapterStep.Failed, "The firmware can't be installed.", "This Card Manager doesn't know the firmware it came with. Press Put BlueRetro back.", CanGoBack: true, Details: details, Host: host));
                else if (now.FailedStarts)
                    Show(new(AdapterStep.Failed, "The new firmware didn't start.", "Press Put BlueRetro back.", CanGoBack: true, Details: details, Host: host));
                else if (_at != null && host != _at && !goOn && !_again)
                    Show(new(AdapterStep.Failed, "This is another adapter than before.", "It has the first half of the install. Press Go on to install the rest.", "Go on", CanGoBack: true, Details: details, Host: host));
                else if (now.Full != "" && !now.Busy)
                {
                    loading = _installed = true;
                    wanted = now.Full;
                    lock (_show)                // either the way back was pressed before this, and nothing is started, or its button is gone
                    {
                        if (_back) continue;
                        if (started?.Elapsed > _t.FullStart) Show(NotThere);
                        else Show(new(AdapterStep.Loading, "Step 2 of 2: starting…", "Leave the Saturn on.", Progress: 1, WayHome: Way));
                    }
                    if (!now.Kept && await AskOrHear(c => net.Tell(host, "keep", c), ct) is { } no) Log("adapter: keep: " + no);
                    started ??= Stopwatch.StartNew();
                }
                else if (now.Busy)
                {
                    asked = true;
                    Show(new(AdapterStep.Loading, "Step 2 of 2: loading the firmware…", "Leave the Saturn on.", Progress: now.Total > 0 ? (double)now.Have / now.Total : 0, Details: details, WayHome: Way));
                }
                else if (!asked || _again || loading)
                {
                    // the first time by itself, and again by itself: a download that broke off changes nothing
                    _again = false; asked = true; loading = true;
                    Show(new(AdapterStep.Loading, "Step 2 of 2: loading the firmware…", now.Text == "" ? "Leave the Saturn on." : now.Text + " Trying again.", CanGoBack: true, Details: details, WayHome: Way, Host: host));
                    if (await AskOrHear(c => Load(host, details, c), ct, untilBack: true) is { } no) Log("adapter: loading: " + no);
                }
                await Pause(_t.Poll, ct);
            }
        }
        finally { _going = false; _lookNet = true; }
    }

    AdapterView NotThere => new(AdapterStep.Failed, "The new firmware hasn't shown up on your WiFi.", "Switch the Saturn off for 5 seconds, then on again, and leave it on. This window goes on by itself.", WayHome: Way);

    /// <summary>The full firmware: from this PC when this Card Manager brings it, else the adapter loads it itself.</summary>
    Task<string?> Load(string host, string details, CancellationToken ct)
    {
        if (full == null) return net.Tell(host, "fetch", ct);
        return net.Give(host, full, n => Show(new(AdapterStep.Loading, "Step 2 of 2: loading the firmware…", "Leave the Saturn on.", Progress: (double)n / full.Image.Length, Details: details, WayHome: Way)), ct);
    }

    const string NoAnswer = "The adapter didn't answer.";

    /// <summary>The way back didn't work. Try again tries just that.</summary>
    async Task NotBack(string no, bool door, CancellationToken ct)
    {
        await UntilAgain(new(AdapterStep.Failed, "That didn't work yet.", no + (door ? " Or hold the adapter's button for 15 seconds: that puts BlueRetro back too."
                 : " Or hold the adapter's button for 15 seconds, let go, wait a minute and do it once more: that puts BlueRetro back too."), "Try again", WayHome: Way), ct);
        _back = true;       // that is what is tried again, on the same adapter,
        _onNet = null;      // with whichever of its programs is there by then
    }

    /// <summary>Back to BlueRetro, which never left the adapter.</summary>
    async Task Return(AdapterState s, CancellationToken ct)
    {
        if (s.Host != _backAt)
        {
            await UntilAgain(new(AdapterStep.Failed, "This is another adapter than before.", "Nothing was changed.", "Look again"), ct);
            _onNet = null;
            return;
        }
        Show(GoingBack);
        bool door = s.Door;
        string? no = null;
        if (!door && (no = await net.Tell(s.Host, "door", ct)) == null)       // only the small first program can do it: the full firmware starts it
        {
            no = NoAnswer;
            for (var sw = Stopwatch.StartNew(); !door && sw.Elapsed < _t.Home;)
            {
                await Pause(_t.Poll, ct);
                door = await net.Ask(s.Host, ct) is { Door: true };      // this one, not any that answers
            }
        }
        if (door) no = await net.Tell(s.Host, "back", ct);
        if (no != null) { await NotBack(no, door, ct); return; }
        _onNet = null;
        radio.Listen();
        for (var sw = Stopwatch.StartNew(); sw.Elapsed < _t.Home && InReach().Count == 0;) await Pause(_t.Poll, ct);
        await UntilAgain(InReach().Count > 0
            ? new(AdapterStep.Back, "BlueRetro is back.", "Your adapter is as it was. Use your controller as usual.", "Look again")
            : new(AdapterStep.Failed, "The adapter restarted, but BlueRetro hasn't shown up here.", "Switch the Saturn off and on. If it still doesn't show up, press Look again.", "Look again", WayHome: Way), ct);
    }
}
