import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import qs.Commons
import qs.Commons as Commons
import qs.Ui

// StudyForge bar widget — monochrome dark study HUD.
// White student glyph on the bar; click -> dark popup card with white font
// and white boundaries: today's progress bar, session/next-task ETA, tasks.
BarWidget {
  id: root
  moduleName: "nilabh.studyforge"
  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  // ---- monochrome dark palette ----
  readonly property color ink:       "#F4F4F5"   // white font + boundaries
  readonly property color inkDim:    "#A6A6AD"
  readonly property color inkFaint:  "#67676E"
  readonly property color panelBg:   "#101013"   // dark panel (gradient base)
  readonly property color track:     "#1A1A1D"
  readonly property color barText:   "#FFFFFF"   // the bar icon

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

  // ---- polling: 30 s idle, 5 s while the popup is open ----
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

  // ---- bar icon: white student glyph ----
  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: "\u{F1A20}"   // md-account_school
    foreground: root.barText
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

  // ---- popup: clean white/black card ----
  PopupCard {
    id: popup
    anchorItem: root
    bar: root.bar
    owner: root
    open: root.popupOpen
    borderColor: root.ink
    contentWidth: popup.fittedContentWidth(Style.space(330))
    contentHeight: popup.fittedContentHeight(column.implicitHeight)

    // dark interior with a subtle top-lit gradient (matches the web surfaces)
    Rectangle {
      anchors.fill: parent
      anchors.margins: -popup.padding
      gradient: Gradient {
        GradientStop { position: 0.0; color: "#17171A" }
        GradientStop { position: 1.0; color: "#101013" }
      }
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
          color: root.ink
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
            color: root.hubUp ? root.inkDim : root.inkFaint
            font.family: Style.font.family
            font.pixelSize: Style.font.caption
            font.letterSpacing: 1
          }
        }
        Item { Layout.fillWidth: true }
        // status LED — pulsing black when a session is live
        Rectangle {
          width: 8; height: 8; radius: 4
          color: root.hubUp ? root.ink : root.inkFaint
          SequentialAnimation on opacity {
            loops: Animation.Infinite
            running: root.live
            NumberAnimation { from: 1; to: 0.25; duration: 800; easing.type: Easing.InOutQuad }
            NumberAnimation { from: 0.25; to: 1; duration: 800; easing.type: Easing.InOutQuad }
          }
        }
      }

      // thin divider
      Rectangle {
        Layout.fillWidth: true
        implicitHeight: 1
        color: root.ink
        opacity: 0.15
      }

      // ===== hub down =====
      Text {
        visible: !root.hubUp
        textFormat: Text.PlainText
        text: strings.t("status_hub_down")
        color: root.ink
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
            color: root.ink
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
            color: root.track
            border.color: root.ink
            border.width: 2
          }
          Rectangle {
            anchors.top: parent.top
            anchors.bottom: parent.bottom
            anchors.left: parent.left
            anchors.margins: 2
            width: {
              var studied = Number(root.widget.studied_minutes_today) || 0
              var planned = Number(root.widget.planned_minutes_today) || 0
              var frac = planned > 0 ? Math.min(1, studied / planned) : (studied > 0 ? 1 : 0)
              return Math.round(frac * (parent.width - 4))
            }
            gradient: Gradient {
              orientation: Gradient.Horizontal
              GradientStop { position: 0.0; color: "#9A9AA0" }
              GradientStop { position: 1.0; color: "#FFFFFF" }
            }
            Behavior on width { NumberAnimation { duration: 400; easing.type: Easing.OutCubic } }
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

      // ===== ETA section =====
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
            color: root.ink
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
              color: root.ink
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
          color: root.ink
          opacity: 0.15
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
              color: st === "open" ? root.inkFaint : root.ink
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
          color: root.inkFaint
          font.family: Style.font.family
          font.pixelSize: Style.font.caption
          opacity: 0.8
        }
      }

      // manage hint
      Text {
        visible: root.hubUp
        textFormat: Text.PlainText
        text: strings.t("manage_hint").arg(root.hubUrl + "/manage")
        color: root.inkFaint
        font.family: Style.font.family
        font.pixelSize: Style.font.caption
        opacity: 0.7
        wrapMode: Text.WordWrap
        Layout.fillWidth: true
      }
    }
  }
}