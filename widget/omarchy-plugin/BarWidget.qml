import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import qs.Commons
import qs.Commons as Commons
import qs.Ui

// StudyForge bar widget — rugged tactical study HUD.
// Same visual language as deadshot-bar: dark panel, forge-orange accents,
// hard offset shadows, hazard separators, corner brackets, scanlines.
// Bar icon: click -> popup card with today's progress bar + session ETA.
BarWidget {
  id: root
  moduleName: "nilabh.studyforge"
  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  // ---- palette (matches deadshot-bar) ----
  readonly property color accent:    "#f0561d"
  readonly property color accentHi:  "#ff6a2b"
  readonly property color panelBg:   "#101014"
  readonly property color panelBg2:  "#16161c"
  readonly property color tileBg:    "#1a1a21"
  readonly property color tileEdge:  "#2c2c34"
  readonly property color ink:       "#ece7df"
  readonly property color inkDim:    "#8a8a92"
  readonly property color ok:        "#58c470"
  readonly property color danger:    "#e05252"

  // ---- config ----
  readonly property string hubUrl: "http://pi.tailcb8887.ts.net:8350"

  // ---- state ----
  property bool popupOpen: false
  property var widget: ({})
  property bool hubUp: false
  property real clockOffset: 0          // hub epoch ms - local epoch ms
  property int tick: 0                  // 1 Hz heartbeat while popup open

  readonly property bool live: hubUp
    && widget.active_session !== null
    && widget.active_session !== undefined
    && typeof widget.active_session === "object"

  Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  function close() { popupOpen = false }

  // ---- polling: 30 s idle (just enough to colour the bar icon),
  //      5 s while the popup is open ----
  Timer {
    interval: root.popupOpen ? 5000 : 30000
    running: true
    repeat: true
    onTriggered: root.poll()
  }
  Timer {
    interval: 1000
    running: root.popupOpen
    repeat: true
    onTriggered: root.tick++
  }
  Component.onCompleted: root.poll()

  function poll() {
    var xhr = new XMLHttpRequest()
    xhr.open("GET", hubUrl + "/api/widget")
    xhr.onreadystatechange = function() {
      if (xhr.readyState === 4) {
        if (xhr.status === 200) {
          try {
            var d = JSON.parse(xhr.responseText)
            root.widget = d
            root.hubUp = true
            root.clockOffset = Date.parse(d.server_time) - Date.now()
          } catch (e) { root.hubUp = false }
        } else {
          root.hubUp = false
        }
      }
    }
    xhr.send()
  }

  // ---- time helpers (hub times are IST ISO strings) ----
  function hubNow() { return Date.now() + root.clockOffset }
  function parseHub(iso) {
    var t = Date.parse(iso)
    return isNaN(t) ? null : t
  }
  // HH:MM straight out of the ISO string — no tz math needed
  function isoClock(iso) {
    return (typeof iso === "string" && iso.length >= 16) ? iso.slice(11, 16) : "--:--"
  }
  function fmtDur(ms) {
    if (ms < 0) ms = 0
    var s = Math.floor(ms / 1000)
    var h = Math.floor(s / 3600)
    var m = Math.floor((s % 3600) / 60)
    var sec = s % 60
    function p(n) { return (n < 10 ? "0" : "") + n }
    return h > 0 ? h + ":" + p(m) + ":" + p(sec) : p(m) + ":" + p(sec)
  }
  function fmtMins(m) {
    m = Math.round(Number(m) || 0)
    if (m >= 60) {
      var h = Math.floor(m / 60), rem = m % 60
      return h + "h " + (rem < 10 ? "0" : "") + rem + "m"
    }
    return m + "m"
  }
  function nextTarget() {
    if (!hubUp || widget.next_task === null || widget.next_task === undefined) return null
    return parseHub(widget.next_task.planned_start)
  }
  function taskState(t) {
    if (t.status === "done") return "done"
    var ts = parseHub(t.planned_start)
    return (ts !== null && ts > hubNow()) ? "open" : "missed"
  }
  function openManage() {
    Qt.openUrlExternally(hubUrl + "/manage")
  }

  // ---- bar icon: the student glyph ----
  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: "\u{F1A20}"   // md-account_school
    foreground: root.live ? root.accent : root.inkDim
    activeColor: root.accentHi
    active: root.live
    tooltipText: root.live
      ? strings.t("tooltip_live")
      : (root.hubUp ? strings.t("tooltip_idle") : strings.t("tooltip_hub_down"))
    onPressed: function(mouseButton) {
      if (mouseButton === Qt.RightButton) {
        root.openManage()
      } else {
        root.popupOpen = !root.popupOpen
      }
    }
  }

  // ---- popup: rugged tactical panel ----
  PopupCard {
    id: popup
    anchorItem: root
    bar: root.bar
    owner: root
    open: root.popupOpen
    borderColor: root.accent
    contentWidth: popup.fittedContentWidth(Style.space(330))
    contentHeight: popup.fittedContentHeight(column.implicitHeight)

    // dark interior covering the themed card background + padding ring
    Rectangle {
      anchors.fill: parent
      anchors.margins: -popup.padding
      color: root.panelBg
    }

    CornerBrackets {
      anchors.fill: parent
      anchors.margins: -popup.padding + 5
      bracketsColor: root.accent
      opacity: 0.85
      z: 6
    }

    ColumnLayout {
      id: column
      width: parent.width
      spacing: Style.space(10)
      z: 5

      // ===== header =====
      RowLayout {
        spacing: Style.space(8)
        Layout.fillWidth: true

        Text {
          textFormat: Text.PlainText
          text: "\u{F1A20}"   // student glyph
          color: root.accent
          font.family: Style.font.family
          font.pixelSize: Style.font.heading
        }
        ColumnLayout {
          spacing: 1
          Text {
            textFormat: Text.PlainText
            text: strings.t("title")
            color: root.ink
            font.family: Style.font.family
            font.pixelSize: Style.font.subtitle
            font.bold: true
            font.letterSpacing: 2.5
          }
          Text {
            textFormat: Text.PlainText
            text: root.hubUp
              ? (root.live
                  ? (widget.active_session.task_title
                      ? "STUDYING: " + String(widget.active_session.task_title).toUpperCase()
                      : strings.t("status_ok"))
                  : strings.t("status_ok"))
              : strings.t("status_hub_down")
            color: root.hubUp ? root.inkDim : root.danger
            font.family: Style.font.family
            font.pixelSize: Style.font.caption
            font.letterSpacing: 1
          }
        }
        Item { Layout.fillWidth: true }
        // status LED — pulsing orange when a session is live
        Rectangle {
          width: 8; height: 8; radius: 4
          color: root.live ? root.accent : (root.hubUp ? root.ok : root.danger)
          SequentialAnimation on opacity {
            loops: Animation.Infinite
            running: root.live
            NumberAnimation { from: 1; to: 0.3; duration: 800; easing.type: Easing.InOutQuad }
            NumberAnimation { from: 0.3; to: 1; duration: 800; easing.type: Easing.InOutQuad }
          }
        }
      }

      // hazard-stripe separator
      Canvas {
        Layout.fillWidth: true
        implicitHeight: 6
        onPaint: {
          var ctx = getContext("2d")
          ctx.clearRect(0, 0, width, height)
          ctx.fillStyle = root.panelBg2
          ctx.fillRect(0, 0, width, height)
          ctx.strokeStyle = root.accent
          ctx.lineWidth = 3
          for (var x = -8; x < width + 8; x += 10) {
            ctx.beginPath(); ctx.moveTo(x, height); ctx.lineTo(x + height, 0); ctx.stroke()
          }
        }
      }

      // ===== hub down =====
      Text {
        visible: !root.hubUp
        textFormat: Text.PlainText
        text: strings.t("status_hub_down")
        color: root.danger
        font.family: Style.font.family
        font.pixelSize: Style.font.body
        wrapMode: Text.WordWrap
        Layout.fillWidth: true
      }

      // ===== today's progress =====
      ColumnLayout {
        visible: root.hubUp
        spacing: Style.space(6)
        Layout.fillWidth: true

        RowLayout {
          spacing: Style.space(8)
          Layout.fillWidth: true
          Text {
            textFormat: Text.PlainText
            text: strings.t("today_header")
            color: root.ink
            font.family: Style.font.family
            font.pixelSize: Style.font.body
            font.bold: true
            font.letterSpacing: 2
          }
          Item { Layout.fillWidth: true }
          Text {
            textFormat: Text.PlainText
            text: root.fmtMins(widget.studied_minutes_today || 0) + " " + strings.t("studied_label")
            color: root.accent
            font.family: Style.font.family
            font.pixelSize: Style.font.body
            font.bold: true
          }
        }

        // chunky progress bar: studied vs planned
        Item {
          Layout.fillWidth: true
          implicitHeight: 18
          Rectangle {
            anchors.fill: parent
            color: root.tileBg
            border.color: root.tileEdge
            border.width: 1
          }
          Rectangle {
            anchors.top: parent.top
            anchors.bottom: parent.bottom
            anchors.left: parent.left
            width: {
              var studied = Number(root.widget.studied_minutes_today) || 0
              var planned = Number(root.widget.planned_minutes_today) || 0
              var frac = planned > 0 ? Math.min(1, studied / planned) : (studied > 0 ? 1 : 0)
              return Math.round(frac * parent.width)
            }
            color: root.accent
            Behavior on width { NumberAnimation { duration: 400; easing.type: Easing.OutCubic } }
          }
          // tick marks every 25%
          Repeater {
            model: 3
            delegate: Rectangle {
              width: 1
              anchors.top: parent.top
              anchors.bottom: parent.bottom
              x: parent.width * (index + 1) / 4
              color: "#000000"
              opacity: 0.35
            }
          }
        }

        Text {
          textFormat: Text.PlainText
          text: (root.fmtMins(widget.planned_minutes_today || 0)) + " " + strings.t("planned_suffix")
          color: root.inkDim
          font.family: Style.font.family
          font.pixelSize: Style.font.caption
          font.letterSpacing: 1
        }
      }

      // ===== ETA tile =====
      ColumnLayout {
        visible: root.hubUp
        spacing: Style.space(4)
        Layout.fillWidth: true

        // live session
        RowLayout {
          visible: root.live
          spacing: Style.space(8)
          Layout.fillWidth: true
          Text {
            textFormat: Text.PlainText
            text: strings.t("eta_live")
            color: root.accent
            font.family: Style.font.family
            font.pixelSize: Style.font.body
            font.bold: true
            font.letterSpacing: 1.5
          }
          Item { Layout.fillWidth: true }
          Text {
            textFormat: Text.PlainText
            text: root.tick >= 0 && root.live
              ? root.fmtDur(root.hubNow() - parseHub(widget.active_session.started_at))
              : "00:00"
            color: root.ink
            font.family: Style.font.family
            font.pixelSize: Style.font.title
            font.bold: true
          }
        }

        // next task countdown
        ColumnLayout {
          visible: root.hubUp && !root.live && nextTarget() !== null
          spacing: Style.space(2)
          Layout.fillWidth: true
          RowLayout {
            spacing: Style.space(8)
            Layout.fillWidth: true
            Text {
              textFormat: Text.PlainText
              text: strings.t("eta_next")
              color: root.inkDim
              font.family: Style.font.family
              font.pixelSize: Style.font.caption
              font.bold: true
              font.letterSpacing: 1.5
            }
            Text {
              textFormat: Text.PlainText
              text: widget.next_task ? String(widget.next_task.title) : ""
              color: root.ink
              font.family: Style.font.family
              font.pixelSize: Style.font.body
              font.bold: true
              elide: Text.ElideRight
              Layout.fillWidth: true
            }
          }
          RowLayout {
            spacing: Style.space(8)
            Text {
              textFormat: Text.PlainText
              text: strings.t("eta_starting_in")
              color: root.inkDim
              font.family: Style.font.family
              font.pixelSize: Style.font.caption
            }
            Text {
              textFormat: Text.PlainText
              text: {
                var tgt = root.nextTarget()
                if (tgt === null) return "--:--"
                return root.tick >= 0 ? root.fmtDur(tgt - root.hubNow()) : "--:--"
              }
              color: root.accent
              font.family: Style.font.family
              font.pixelSize: Style.font.title
              font.bold: true
            }
            Item { Layout.fillWidth: true }
            Text {
              textFormat: Text.PlainText
              text: widget.next_task
                ? root.isoClock(widget.next_task.planned_start) + " · " + root.fmtMins(widget.next_task.planned_minutes)
                : ""
              color: root.inkDim
              font.family: Style.font.family
              font.pixelSize: Style.font.caption
            }
          }
        }

        // nothing scheduled
        Text {
          visible: root.hubUp && !root.live && nextTarget() === null
          textFormat: Text.PlainText
          text: strings.t("eta_none") + "\n" + strings.t("eta_none_hint")
          color: root.inkDim
          font.family: Style.font.family
          font.pixelSize: Style.font.body
          wrapMode: Text.WordWrap
          Layout.fillWidth: true
        }
      }

      // ===== tasks today =====
      ColumnLayout {
        visible: root.hubUp
        spacing: Style.space(5)
        Layout.fillWidth: true

        Text {
          textFormat: Text.PlainText
          text: strings.t("tasks_header")
          color: root.ink
          font.family: Style.font.family
          font.pixelSize: Style.font.body
          font.bold: true
          font.letterSpacing: 2
        }
        Rectangle {
          Layout.fillWidth: true
          implicitHeight: 1
          color: root.accent
          opacity: 0.5
        }

        Repeater {
          model: root.hubUp ? (widget.tasks_today || []) : []
          delegate: RowLayout {
            spacing: Style.space(7)
            Layout.fillWidth: true
            property string st: root.taskState(modelData)

            Text {
              textFormat: Text.PlainText
              text: st === "done" ? "\u{2713}" : (st === "open" ? "\u{25CB}" : "\u{2715}")
              color: st === "done" ? root.ok : (st === "open" ? root.inkDim : root.danger)
              font.family: Style.font.family
              font.pixelSize: Style.font.body
              font.bold: true
            }
            Text {
              textFormat: Text.PlainText
              text: root.isoClock(modelData.planned_start)
              color: root.inkDim
              font.family: Style.font.family
              font.pixelSize: Style.font.caption
            }
            Text {
              textFormat: Text.PlainText
              text: String(modelData.title || "?")
              color: st === "done" ? root.inkDim : root.ink
              font.family: Style.font.family
              font.pixelSize: Style.font.body
              elide: Text.ElideRight
              Layout.fillWidth: true
            }
            Text {
              textFormat: Text.PlainText
              text: root.fmtMins(modelData.planned_minutes || 0)
              color: root.inkDim
              font.family: Style.font.family
              font.pixelSize: Style.font.caption
            }
          }
        }

        Text {
          visible: root.hubUp && (widget.tasks_today || []).length === 0
          textFormat: Text.PlainText
          text: strings.t("no_tasks")
          color: root.inkDim
          font.family: Style.font.family
          font.pixelSize: Style.font.caption
          opacity: 0.7
        }
      }

      // manage hint
      Text {
        visible: root.hubUp
        textFormat: Text.PlainText
        text: strings.t("manage_hint").arg(root.hubUrl + "/manage")
        color: root.inkDim
        font.family: Style.font.family
        font.pixelSize: Style.font.caption
        opacity: 0.5
        wrapMode: Text.WordWrap
        Layout.fillWidth: true
      }
    }

    // scanline + diagonal-stripe texture over the whole panel
    Canvas {
      anchors.fill: parent
      z: 20
      opacity: 0.55
      onPaint: {
        var ctx = getContext("2d")
        ctx.clearRect(0, 0, width, height)
        ctx.fillStyle = "rgba(0,0,0,0.16)"
        for (var y = 0; y < height; y += 3) ctx.fillRect(0, y, width, 1)
        ctx.strokeStyle = "rgba(255,255,255,0.02)"
        ctx.lineWidth = 1
        for (var x = -height; x < width; x += 26) {
          ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x + height, height); ctx.stroke()
        }
      }
    }
  }

  // ---- corner reticle brackets (FPS HUD) ----
  component CornerBrackets: Item {
    property color bracketsColor: "#f0561d"

    Rectangle { x: 0; y: 0; width: 14; height: 2; color: bracketsColor }
    Rectangle { x: 0; y: 0; width: 2; height: 14; color: bracketsColor }
    Rectangle { x: parent.width - 14; y: 0; width: 14; height: 2; color: bracketsColor }
    Rectangle { x: parent.width - 2; y: 0; width: 2; height: 14; color: bracketsColor }
    Rectangle { x: 0; y: parent.height - 2; width: 14; height: 2; color: bracketsColor }
    Rectangle { x: 0; y: parent.height - 14; width: 2; height: 14; color: bracketsColor }
    Rectangle { x: parent.width - 14; y: parent.height - 2; width: 14; height: 2; color: bracketsColor }
    Rectangle { x: parent.width - 2; y: parent.height - 14; width: 2; height: 14; color: bracketsColor }
  }
}