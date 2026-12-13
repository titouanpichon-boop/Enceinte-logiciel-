namespace AudioSwitch;

/// <summary>L'application : icône près de l'horloge, menu, raccourci, bascule.</summary>
public sealed class TrayApp : ApplicationContext
{
    private readonly AppSettings _settings;
    private readonly NotifyIcon _tray;
    private readonly ContextMenuStrip _menu;
    private readonly ToolStripMenuItem _miSpeakers, _miHeadset, _miSettings, _miStartup, _miQuit;
    private readonly HotkeyManager _hotkey;
    private readonly System.Windows.Forms.Timer _poll;
    private SettingsForm? _settingsForm;
    private AudioMode _shownMode;
    private bool _headsetWasActive;
    private DateTime _lastToggle = DateTime.MinValue;

    public TrayApp()
    {
        _settings = AppSettings.Load(out bool firstRun);
        if (firstRun)
        {
            TryRun(() => { _settings.AutoDetect(); _settings.Save(); });
        }
        Startup.FixPathIfMoved();

        _miSpeakers = new ToolStripMenuItem("Enceintes", AppIcons.Speakers.ToBitmap(), (_, _) => Apply(AudioMode.Speakers));
        _miHeadset = new ToolStripMenuItem("Casque", AppIcons.Headset.ToBitmap(), (_, _) => Apply(AudioMode.Headset));
        _miSettings = new ToolStripMenuItem("Réglages…", null, (_, _) => OpenSettings());
        _miStartup = new ToolStripMenuItem("Lancer au démarrage de Windows", null, (_, _) => ToggleStartup());
        _miQuit = new ToolStripMenuItem("Quitter", null, (_, _) => Quit());

        _menu = new ContextMenuStrip();
        _menu.Items.AddRange(new ToolStripItem[]
        {
            _miSpeakers, _miHeadset, new ToolStripSeparator(),
            _miSettings, _miStartup, new ToolStripSeparator(), _miQuit,
        });
        _menu.Opening += (_, _) =>
        {
            _miStartup.Checked = Startup.IsEnabled;
            RefreshFromSystem();
        };

        _tray = new NotifyIcon
        {
            ContextMenuStrip = _menu,
            Icon = AppIcons.For(_settings.LastMode),
            Text = "AudioSwitch",
            Visible = true,
        };
        _tray.MouseClick += (_, e) =>
        {
            if (e.Button == MouseButtons.Left) Toggle();
        };

        _hotkey = new HotkeyManager();
        _hotkey.Pressed += Toggle;
        RegisterHotkey();

        _shownMode = _settings.LastMode;
        RefreshFromSystem(force: true);
        _headsetWasActive = SafeIsActive(_settings.HeadsetOutput?.Id);

        // Surveille les changements faits ailleurs (panneau Son, casque débranché…).
        _poll = new System.Windows.Forms.Timer { Interval = 2000 };
        _poll.Tick += (_, _) => Poll();
        _poll.Start();

        if (firstRun)
        {
            // Premier lancement : rien à configurer si le casque et les enceintes sont trouvés.
            TryRun(() => Startup.Set(true));
            if (_settings.HeadsetOutput != null && _settings.Speakers != null)
            {
                Notify("AudioSwitch est prêt ✔",
                    $"Casque : {_settings.HeadsetOutput.Name}\nEnceintes : {_settings.Speakers.Name}\n"
                    + "Cliquez sur l'icône (ou Ctrl+Alt+H) pour basculer.", ToolTipIcon.Info, force: true);
            }
            else
            {
                Notify("AudioSwitch : une dernière étape",
                    "Casque ou enceintes non trouvés. Choisissez-les dans la fenêtre Réglages.", ToolTipIcon.Info, force: true);
                OpenSettings();
            }
        }
    }

    // ------------------------------------------------------------------ bascule

    private void Toggle()
    {
        if (_settingsForm != null) { _settingsForm.Activate(); return; }

        // Évite un double basculement sur un double-clic.
        if ((DateTime.Now - _lastToggle).TotalMilliseconds < 400) return;
        _lastToggle = DateTime.Now;

        AudioMode current = DetectMode() ?? _settings.LastMode;
        Apply(current == AudioMode.Headset ? AudioMode.Speakers : AudioMode.Headset);
    }

    private void Apply(AudioMode mode, string? reason = null)
    {
        try
        {
            if (mode == AudioMode.Headset) ApplyHeadset(reason);
            else ApplySpeakers(reason);
        }
        catch (Exception ex)
        {
            Notify("Impossible de changer de périphérique", ex.Message, ToolTipIcon.Error, force: true);
        }
    }

    private void ApplyHeadset(string? reason)
    {
        if (_settings.HeadsetOutput == null)
        {
            Notify("Casque non configuré", "Choisissez votre casque dans Réglages.", ToolTipIcon.Warning, force: true);
            OpenSettings();
            return;
        }

        string? outId = Resolve(_settings.HeadsetOutput, DataFlow.Render);
        if (outId == null)
        {
            Notify("Casque introuvable",
                $"« {_settings.HeadsetOutput.Name} » n'est pas branché (ou est désactivé). "
                + "Branchez-le puis réessayez. Rien n'a été changé.", ToolTipIcon.Warning, force: true);
            RefreshFromSystem(force: true);
            return;
        }

        CoreAudio.SetDefault(outId);
        _headsetWasActive = true;

        string message = reason ?? "Son et micro sur le casque.";
        ToolTipIcon icon = ToolTipIcon.Info;
        bool force = false;
        if (_settings.HeadsetMic != null)
        {
            string? micId = Resolve(_settings.HeadsetMic, DataFlow.Capture);
            if (micId != null) CoreAudio.SetDefault(micId);
            else
            {
                message = $"Son sur le casque, mais le micro « {_settings.HeadsetMic.Name} » est introuvable : micro inchangé.";
                icon = ToolTipIcon.Warning;
                force = true;
            }
        }
        Done(AudioMode.Headset, "🎧 Casque", message, icon, force);
    }

    private void ApplySpeakers(string? reason)
    {
        if (_settings.Speakers == null)
        {
            Notify("Enceintes non configurées", "Choisissez vos enceintes dans Réglages.", ToolTipIcon.Warning, force: true);
            OpenSettings();
            return;
        }

        string? outId = Resolve(_settings.Speakers, DataFlow.Render);
        if (outId == null)
        {
            Notify("Enceintes introuvables",
                $"« {_settings.Speakers.Name} » n'est pas branché (ou est désactivé). Rien n'a été changé.",
                ToolTipIcon.Warning, force: true);
            RefreshFromSystem(force: true);
            return;
        }

        CoreAudio.SetDefault(outId);

        string message = reason ?? (_settings.SpeakersMic == null ? "Son sur les enceintes." : "Son sur les enceintes, micro changé.");
        ToolTipIcon icon = ToolTipIcon.Info;
        bool force = reason != null;
        if (_settings.SpeakersMic != null)
        {
            string? micId = Resolve(_settings.SpeakersMic, DataFlow.Capture);
            if (micId != null) CoreAudio.SetDefault(micId);
            else
            {
                message = $"Son sur les enceintes, mais le micro « {_settings.SpeakersMic.Name} » est introuvable : micro inchangé.";
                icon = ToolTipIcon.Warning;
                force = true;
            }
        }
        Done(AudioMode.Speakers, "🔊 Enceintes", message, icon, force);
    }

    private void Done(AudioMode mode, string title, string message, ToolTipIcon icon, bool force)
    {
        _settings.LastMode = mode;
        TryRun(_settings.Save);
        ShowMode(mode);
        Notify(title, message, icon, force);
    }

    /// <summary>
    /// Renvoie l'identifiant actif du périphérique. Si l'identifiant a changé
    /// (casque USB branché sur un autre port), on le retrouve par son nom.
    /// </summary>
    private string? Resolve(DeviceRef dev, DataFlow flow)
    {
        if (CoreAudio.IsActive(dev.Id)) return dev.Id;
        if (string.IsNullOrEmpty(dev.Name)) return null;

        var match = CoreAudio.GetActiveDevices(flow)
            .FirstOrDefault(d => string.Equals(d.Name, dev.Name, StringComparison.OrdinalIgnoreCase));
        if (match == null) return null;

        dev.Id = match.Id;
        TryRun(_settings.Save);
        return match.Id;
    }

    // ------------------------------------------------------------- état affiché

    /// <summary>Mode réellement actif dans Windows, ou null si la sortie est un autre périphérique.</summary>
    private AudioMode? DetectMode()
    {
        string? current = CoreAudio.GetDefaultId(DataFlow.Render, Role.Console);
        if (current == null) return null;
        if (current == _settings.HeadsetOutput?.Id) return AudioMode.Headset;
        if (current == _settings.Speakers?.Id) return AudioMode.Speakers;
        return null;
    }

    private void RefreshFromSystem(bool force = false)
    {
        AudioMode? mode = null;
        try { mode = DetectMode(); } catch { /* Core Audio momentanément indisponible */ }

        if (mode is AudioMode m)
        {
            if (force || m != _shownMode)
            {
                _settings.LastMode = m;
                ShowMode(m);
            }
        }
        else
        {
            ShowMode(_shownMode, otherDevice: true);
        }
    }

    private void Poll()
    {
        RefreshFromSystem();

        // Casque débranché alors qu'on était en mode Casque : retour propre sur les enceintes.
        bool headsetActive = SafeIsActive(_settings.HeadsetOutput?.Id);
        if (_headsetWasActive && !headsetActive && _settings.LastMode == AudioMode.Headset)
        {
            _headsetWasActive = false;
            Apply(AudioMode.Speakers, "Casque débranché : retour sur les enceintes.");
            return;
        }
        _headsetWasActive = headsetActive;
    }

    private void ShowMode(AudioMode mode, bool otherDevice = false)
    {
        _shownMode = mode;
        _tray.Icon = AppIcons.For(mode);
        _tray.Text = otherDevice
            ? "AudioSwitch – autre sortie active"
            : mode == AudioMode.Headset ? "AudioSwitch – Casque" : "AudioSwitch – Enceintes";
        _miHeadset.Checked = !otherDevice && mode == AudioMode.Headset;
        _miSpeakers.Checked = !otherDevice && mode == AudioMode.Speakers;
    }

    private void Notify(string title, string text, ToolTipIcon icon = ToolTipIcon.Info, bool force = false)
    {
        if (!force && !_settings.ShowNotifications) return;
        _tray.ShowBalloonTip(2500, title, text, icon);
    }

    // ------------------------------------------------------------ menu, réglages

    private void OpenSettings()
    {
        if (_settingsForm != null)
        {
            _settingsForm.WindowState = FormWindowState.Normal;
            _settingsForm.Activate();
            return;
        }

        // Pendant la saisie d'un nouveau raccourci, l'ancien ne doit pas l'intercepter.
        _hotkey.Unregister();

        _settingsForm = new SettingsForm(_settings);
        _settingsForm.FormClosed += (_, _) =>
        {
            bool saved = _settingsForm.DialogResult == DialogResult.OK;
            _settingsForm.Dispose();
            _settingsForm = null;
            if (saved)
            {
                TryRun(_settings.Save);
                _headsetWasActive = SafeIsActive(_settings.HeadsetOutput?.Id);
                RefreshFromSystem(force: true);
            }
            RegisterHotkey(announceSuccess: saved);
        };
        _settingsForm.Show();
        _settingsForm.Activate();
    }

    private void RegisterHotkey(bool announceSuccess = false)
    {
        if (_hotkey.Register(_settings.Hotkey))
        {
            if (announceSuccess)
                Notify("Réglages enregistrés",
                    string.IsNullOrEmpty(_settings.Hotkey) ? "Aucun raccourci clavier." : $"Raccourci : {_settings.Hotkey}");
        }
        else
        {
            Notify("Raccourci indisponible",
                $"« {_settings.Hotkey} » est déjà utilisé par un autre programme. Choisissez-en un autre dans Réglages.",
                ToolTipIcon.Warning, force: true);
        }
    }

    private void ToggleStartup()
    {
        try
        {
            bool enable = !Startup.IsEnabled;
            Startup.Set(enable);
            _miStartup.Checked = enable;
            Notify("AudioSwitch",
                enable ? "Se lancera automatiquement au démarrage de Windows." : "Ne se lancera plus au démarrage.",
                ToolTipIcon.Info, force: true);
        }
        catch (Exception ex)
        {
            Notify("Démarrage automatique impossible", ex.Message, ToolTipIcon.Error, force: true);
        }
    }

    private void Quit()
    {
        _poll.Stop();
        _hotkey.Dispose();
        _settingsForm?.Close();
        _tray.Visible = false;
        _tray.Dispose();
        _menu.Dispose();
        ExitThread();
    }

    // ------------------------------------------------------------------ outils

    private static bool SafeIsActive(string? id)
    {
        try { return CoreAudio.IsActive(id); }
        catch { return false; }
    }

    private void TryRun(Action action)
    {
        try { action(); }
        catch (Exception ex)
        {
            Notify("AudioSwitch", ex.Message, ToolTipIcon.Warning, force: true);
        }
    }
}
