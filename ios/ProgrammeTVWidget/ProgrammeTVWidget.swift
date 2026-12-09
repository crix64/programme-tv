import SwiftUI
import WidgetKit

@main
struct ProgrammeTVWidgets: WidgetBundle {
    var body: some Widget {
        CeSoirWidget()
        MaintenantWidget()
    }
}

enum WidgetMode {
    case now, evening

    var title: String { self == .now ? "En ce moment" : "Ce soir" }
    var description: String {
        self == .now ? "Les programmes en cours sur tes premières chaînes."
                     : "Le programme de la soirée sur tes premières chaînes."
    }
}

// MARK: - Timeline

struct GuideEntry: TimelineEntry {
    let date: Date
    let slots: [Slot]
    let mode: WidgetMode
}

struct GuideProvider: TimelineProvider {
    let mode: WidgetMode

    func placeholder(in context: Context) -> GuideEntry {
        GuideEntry(date: .now, slots: [], mode: mode)
    }

    func getSnapshot(in context: Context, completion: @escaping (GuideEntry) -> Void) {
        let data = EPGLoader.loadCached()
        completion(entry(for: .now, data: data, family: context.family))
    }

    func getTimeline(in context: Context, completion: @escaping (Timeline<GuideEntry>) -> Void) {
        let family = context.family
        Task {
            var data = EPGLoader.loadCached()
            if data == nil || Date().timeIntervalSince(data!.generatedDate) > 3 * 3600 {
                if let fresh = try? await EPGLoader.fetch() { data = fresh }
            }
            let now = Date()
            // une entrée toutes les 10 min pendant 2 h, puis nouvelle timeline
            let entries = (0..<12).map { i in
                entry(for: now.addingTimeInterval(Double(i) * 600), data: data, family: family)
            }
            completion(Timeline(entries: entries, policy: .after(now.addingTimeInterval(2 * 3600))))
        }
    }

    private func entry(for date: Date, data: EPGData?, family: WidgetFamily) -> GuideEntry {
        let limit = family == .systemLarge ? 7 : 3
        var slots: [Slot] = []
        for channel in data?.channels ?? [] {
            let program = mode == .now ? channel.current(at: date) : data?.evening(channel, slot: 0, date: date)
            if let program { slots.append(Slot(channel: channel, program: program)) }
            if slots.count == limit { break }
        }
        return GuideEntry(date: date, slots: slots, mode: mode)
    }
}

// MARK: - Widget

// Le protocole Widget exige un init() sans paramètre : un type par widget.
struct CeSoirWidget: Widget {
    var body: some WidgetConfiguration { guideConfiguration(kind: "CeSoirWidget", mode: .evening) }
}

struct MaintenantWidget: Widget {
    var body: some WidgetConfiguration { guideConfiguration(kind: "MaintenantWidget", mode: .now) }
}

private func guideConfiguration(kind: String, mode: WidgetMode) -> some WidgetConfiguration {
    StaticConfiguration(kind: kind, provider: GuideProvider(mode: mode)) { entry in
        GuideWidgetView(entry: entry)
            .containerBackground(.fill.tertiary, for: .widget)
    }
    .configurationDisplayName(mode.title)
    .description(mode.description)
    .supportedFamilies([.systemMedium, .systemLarge])
}

struct GuideWidgetView: View {
    let entry: GuideEntry

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack {
                Label(entry.mode.title, systemImage: entry.mode == .now ? "tv" : "moon.stars")
                    .font(.caption.weight(.bold))
                    .foregroundStyle(Color.accentColor)
                Spacer()
                if entry.mode == .now {
                    Text(Fmt.time(entry.date)).font(.caption2).foregroundStyle(.secondary)
                }
            }
            if entry.slots.isEmpty {
                Spacer()
                Text("Ouvre l'app pour charger le programme")
                    .font(.footnote)
                    .foregroundStyle(.secondary)
                Spacer()
            } else {
                ForEach(entry.slots) { slot in
                    WidgetRow(slot: slot, mode: entry.mode, date: entry.date)
                }
                Spacer(minLength: 0)
            }
        }
    }
}

struct WidgetRow: View {
    let slot: Slot
    let mode: WidgetMode
    let date: Date

    var body: some View {
        HStack(spacing: 8) {
            Text(slot.channel.name)
                .font(.caption2.weight(.semibold))
                .foregroundStyle(.secondary)
                .lineLimit(1)
                .frame(width: 62, alignment: .leading)
            VStack(alignment: .leading, spacing: 2) {
                Text(slot.program.title)
                    .font(.footnote.weight(.semibold))
                    .lineLimit(1)
                if mode == .now {
                    ProgressView(value: slot.program.progress(at: date))
                        .tint(.accentColor)
                        .scaleEffect(x: 1, y: 0.6, anchor: .center)
                } else if let category = slot.program.category {
                    Text(category)
                        .font(.caption2)
                        .foregroundStyle(.secondary)
                        .lineLimit(1)
                }
            }
            Spacer(minLength: 4)
            Text(Fmt.time(mode == .now ? slot.program.end : slot.program.start))
                .font(.caption2)
                .foregroundStyle(.secondary)
                .monospacedDigit()
        }
    }
}
