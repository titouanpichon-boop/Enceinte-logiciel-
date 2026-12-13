namespace AudioSwitch;

/// <summary>Fenêtre « Réglages » : choix des périphériques et du raccourci.</summary>
public sealed class SettingsForm : Form
{
    private readonly AppSettings _settings;
    private readonly ComboBox _speakers = MakeCombo();
    private readonly ComboBox _speakersMic = MakeCombo();
    private readonly ComboBox _headsetOut = MakeCombo();
    private readonly ComboBox _headsetMic = MakeCombo();
    private readonly TextBox _hotkey = new() { Width = 200, ReadOnly = true, BackColor = SystemColors.Window, ShortcutsEnabled = false };
    private readonly CheckBox _notifications = new() { Text = "Afficher une notification à chaque bascule", AutoSize = true };

    private const string KeepMicLabel = "(ne pas changer le micro)";
    private const string NoneLabel = "(aucun)";

    public SettingsForm(AppSettings settings)
    {
        _settings = settings;

        Text = "AudioSwitch – Réglages";
        Icon = AppIcons.Headset;
        Font = SystemFonts.MessageBoxFont ?? Font;
        FormBorderStyle = FormBorderStyle.FixedDialog;
        MaximizeBox = false;
        MinimizeBox = false;
        StartPosition = FormStartPosition.CenterScreen;
        AutoSize = true;
        AutoSizeMode = AutoSizeMode.GrowAndShrink;
        Padding = new Padding(14);

        var grid = new TableLayoutPanel
        {
            ColumnCount = 2,
            AutoSize = true,
            AutoSizeMode = AutoSizeMode.GrowAndShrink,
            Dock = DockStyle.Fill,
        };
        grid.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
        grid.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));

        AddSection(grid, "🔊  Mode Enceintes");
        AddRow(grid, "Sortie (enceintes) :", _speakers);
        AddRow(grid, "Micro :", _speakersMic);

        AddSection(grid, "🎧  Mode Casque");
        AddRow(grid, "Casque (sortie) :", _headsetOut);
        AddRow(grid, "Casque (micro) :", _headsetMic);

        AddSection(grid, "⚙  Options");
        AddRow(grid, "Raccourci clavier :", _hotkey);
        AddHint(grid, "Cliquez dans la case puis appuyez sur la combinaison (ex. Ctrl+Alt+H).\n"
                      + "Touche Retour arrière : aucun raccourci.");
        grid.Controls.Add(new Label(), 0, grid.RowCount);
        grid.Controls.Add(_notifications, 1, grid.RowCount++);

        var save = new Button { Text = "Enregistrer", AutoSize = true, DialogResult = DialogResult.None };
        var cancel = new Button { Text = "Annuler", AutoSize = true, DialogResult = DialogResult.Cancel };
        var refresh = new Button { Text = "Actualiser la liste", AutoSize = true };
        save.Click += (_, _) => Save();
        refresh.Click += (_, _) => FillDevices(keepCurrentSelection: true);

        var buttons = new FlowLayoutPanel
        {
            FlowDirection = FlowDirection.RightToLeft,
            AutoSize = true,
            Dock = DockStyle.Fill,
            Margin = new Padding(0, 14, 0, 0),
        };
        buttons.Controls.AddRange(new Control[] { cancel, save, refresh });
        grid.Controls.Add(buttons, 0, grid.RowCount);
        grid.SetColumnSpan(buttons, 2);
        grid.RowCount++;

        Controls.Add(grid);
        AcceptButton = save;
        CancelButton = cancel;

        _hotkey.Text = settings.Hotkey;
        _hotkey.KeyDown += OnHotkeyKeyDown;
        _notifications.Checked = settings.ShowNotifications;

        FillDevices(keepCurrentSelection: false);
    }

    // ------------------------------------------------------------ périphériques

    private sealed class DeviceItem
    {
        public AudioDevice? Device { get; init; }
        public string Label { get; init; } = "";
        public override string ToString() => Label;
    }

    private void FillDevices(bool keepCurrentSelection)
    {
        List<AudioDevice> outputs, mics;
        try
        {
            outputs = CoreAudio.GetActiveDevices(DataFlow.Render);
            mics = CoreAudio.GetActiveDevices(DataFlow.Capture);
        }
        catch (Exception ex)
        {
            MessageBox.Show(this, "Impossible de lire les périphériques audio :\n" + ex.Message, "AudioSwitch",
                MessageBoxButtons.OK, MessageBoxIcon.Warning);
            return;
        }

        DeviceRef? Current(ComboBox c, DeviceRef? saved) =>
            keepCurrentSelection ? DeviceRef.From((c.SelectedItem as DeviceItem)?.Device) : saved;

        Fill(_speakers, outputs, Current(_speakers, _settings.Speakers), NoneLabel);
        Fill(_speakersMic, mics, Current(_speakersMic, _settings.SpeakersMic), KeepMicLabel);
        Fill(_headsetOut, outputs, Current(_headsetOut, _settings.HeadsetOutput), NoneLabel);
        Fill(_headsetMic, mics, Current(_headsetMic, _settings.HeadsetMic), NoneLabel);
    }

    private static void Fill(ComboBox combo, List<AudioDevice> devices, DeviceRef? selected, string emptyLabel)
    {
        combo.BeginUpdate();
        combo.Items.Clear();
        combo.Items.Add(new DeviceItem { Label = emptyLabel });
        foreach (var d in devices)
            combo.Items.Add(new DeviceItem { Device = d, Label = d.Name });

        int index = 0;
        if (selected != null)
        {
            index = combo.Items.Cast<DeviceItem>().ToList().FindIndex(i => i.Device?.Id == selected.Id);
            if (index < 0)
                index = combo.Items.Cast<DeviceItem>().ToList().FindIndex(i =>
                    i.Device != null && string.Equals(i.Device.Name, selected.Name, StringComparison.OrdinalIgnoreCase));
            if (index < 0 && selected.Id != null)
            {
                // Périphérique enregistré mais débranché : on le garde dans la liste.
                combo.Items.Add(new DeviceItem
                {
                    Device = new AudioDevice(selected.Id, selected.Name ?? selected.Id),
                    Label = $"{selected.Name} (débranché)",
                });
                index = combo.Items.Count - 1;
            }
        }
        combo.SelectedIndex = Math.Max(0, index);
        combo.EndUpdate();
    }

    // ------------------------------------------------------------------- saisie

    private void OnHotkeyKeyDown(object? sender, KeyEventArgs e)
    {
        e.SuppressKeyPress = true;
        e.Handled = true;

        if (e.KeyCode is Keys.Back or Keys.Delete && e.Modifiers == Keys.None)
        {
            _hotkey.Text = "";
            return;
        }
        if (e.KeyCode == Keys.Tab && e.Modifiers == Keys.None)
        {
            SelectNextControl(_hotkey, true, true, true, true);
            return;
        }
        string? text = HotkeyManager.Format(e.KeyData);
        if (text != null) _hotkey.Text = text;
    }

    private void Save()
    {
        var headsetOut = (_headsetOut.SelectedItem as DeviceItem)?.Device;
        var speakers = (_speakers.SelectedItem as DeviceItem)?.Device;

        if (speakers == null || headsetOut == null)
        {
            MessageBox.Show(this, "Choisissez au moins la sortie des enceintes et la sortie du casque.",
                "AudioSwitch", MessageBoxButtons.OK, MessageBoxIcon.Information);
            return;
        }
        if (speakers.Id == headsetOut.Id)
        {
            MessageBox.Show(this, "Les enceintes et le casque doivent être deux périphériques différents.",
                "AudioSwitch", MessageBoxButtons.OK, MessageBoxIcon.Information);
            return;
        }
        if (_hotkey.Text.Length > 0 && !HotkeyManager.TryParse(_hotkey.Text, out _, out _))
        {
            MessageBox.Show(this, "Raccourci invalide. Utilisez Ctrl, Alt ou Shift avec une touche.",
                "AudioSwitch", MessageBoxButtons.OK, MessageBoxIcon.Information);
            return;
        }

        _settings.Speakers = DeviceRef.From(speakers);
        _settings.SpeakersMic = DeviceRef.From((_speakersMic.SelectedItem as DeviceItem)?.Device);
        _settings.HeadsetOutput = DeviceRef.From(headsetOut);
        _settings.HeadsetMic = DeviceRef.From((_headsetMic.SelectedItem as DeviceItem)?.Device);
        _settings.Hotkey = _hotkey.Text;
        _settings.ShowNotifications = _notifications.Checked;

        DialogResult = DialogResult.OK;
        Close();
    }

    // ------------------------------------------------------------------ mise en page

    private static ComboBox MakeCombo() => new()
    {
        DropDownStyle = ComboBoxStyle.DropDownList,
        Width = 380,
        DropDownWidth = 480,
    };

    private static void AddSection(TableLayoutPanel grid, string title)
    {
        var label = new Label
        {
            Text = title,
            AutoSize = true,
            Font = new Font(SystemFonts.MessageBoxFont ?? Control.DefaultFont, FontStyle.Bold),
            Margin = new Padding(0, grid.RowCount == 0 ? 0 : 14, 0, 4),
        };
        grid.Controls.Add(label, 0, grid.RowCount);
        grid.SetColumnSpan(label, 2);
        grid.RowCount++;
    }

    private static void AddRow(TableLayoutPanel grid, string caption, Control control)
    {
        var label = new Label { Text = caption, AutoSize = true, Anchor = AnchorStyles.Left, Margin = new Padding(12, 6, 8, 6) };
        control.Margin = new Padding(0, 3, 0, 3);
        grid.Controls.Add(label, 0, grid.RowCount);
        grid.Controls.Add(control, 1, grid.RowCount);
        grid.RowCount++;
    }

    private static void AddHint(TableLayoutPanel grid, string text)
    {
        var hint = new Label { Text = text, AutoSize = true, ForeColor = SystemColors.GrayText, Margin = new Padding(0, 0, 0, 6) };
        grid.Controls.Add(new Label(), 0, grid.RowCount);
        grid.Controls.Add(hint, 1, grid.RowCount);
        grid.RowCount++;
    }
}
