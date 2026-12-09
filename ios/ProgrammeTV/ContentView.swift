import SwiftUI

enum GuideTab: Int, CaseIterable {
    case now, evening, late

    var title: String {
        switch self {
        case .now: "En ce moment"
        case .evening: "Ce soir"
        case .late: "2e partie"
        }
    }

    var icon: String {
        switch self {
        case .now: "dot.radiowaves.left.and.right"
        case .evening: "moon"
        case .late: "moon.stars"
        }
    }
}

struct ContentView: View {
    var body: some View {
        TabView {
            ForEach(GuideTab.allCases, id: \.self) { tab in
                GuideListView(tab: tab)
                    .tabItem { Label(tab.title, systemImage: tab.icon) }
            }
            SearchView()
                .tabItem { Label("Recherche", systemImage: "magnifyingglass") }
        }
    }
}

// MARK: - Liste d'un onglet

struct GuideListView: View {
    let tab: GuideTab
    @EnvironmentObject private var store: EPGStore
    @State private var selected: Slot?

    var body: some View {
        NavigationStack {
            TimelineView(.periodic(from: .now, by: 60)) { context in
                let items = slots(at: context.date)
                List {
                    if let message = store.errorMessage, store.data != nil {
                        Label(message, systemImage: "wifi.slash")
                            .font(.footnote)
                            .foregroundStyle(.secondary)
                    }
                    ForEach(items) { slot in
                        Button { selected = slot } label: {
                            ProgramRow(slot: slot, showProgress: tab == .now, date: context.date)
                        }
                        .buttonStyle(.plain)
                    }
                }
                .listStyle(.plain)
                .overlay { emptyState(items.isEmpty) }
            }
            .navigationTitle(tab.title)
            .toolbar {
                if tab != .now {
                    ToolbarItem(placement: .topBarTrailing) {
                        Text(tab == .evening ? "dès 21h" : "dès 22h45")
                            .font(.caption)
                            .foregroundStyle(.secondary)
                    }
                }
            }
            .refreshable { await store.load(force: true) }
            .sheet(item: $selected) { slot in
                ProgramDetailView(slot: slot)
            }
        }
    }

    private func slots(at date: Date) -> [Slot] {
        switch tab {
        case .now: store.nowSlots(at: date)
        case .evening: store.eveningSlots(slot: 0, at: date)
        case .late: store.eveningSlots(slot: 1, at: date)
        }
    }

    @ViewBuilder
    private func emptyState(_ isEmpty: Bool) -> some View {
        if isEmpty {
            if store.isLoading {
                ProgressView("Chargement du programme…")
            } else if let message = store.errorMessage {
                ContentUnavailableView {
                    Label("Programme indisponible", systemImage: "tv.slash")
                } description: {
                    Text(message)
                } actions: {
                    Button("Réessayer") { Task { await store.load(force: true) } }
                }
            } else {
                ContentUnavailableView("Aucun programme", systemImage: "tv",
                                       description: Text("Tire vers le bas pour mettre à jour."))
            }
        }
    }
}

// MARK: - Ligne

struct ProgramRow: View {
    let slot: Slot
    var showProgress = false
    var showDay = false
    var date: Date = .now

    var body: some View {
        HStack(alignment: .top, spacing: 12) {
            ChannelLogo(channel: slot.channel, size: 44)

            VStack(alignment: .leading, spacing: 3) {
                HStack(spacing: 6) {
                    Text(slot.channel.name)
                        .font(.caption.weight(.semibold))
                        .foregroundStyle(.secondary)
                    if slot.program.isLive(at: date) && !showProgress {
                        LiveBadge()
                    }
                }
                Text(slot.program.title)
                    .font(.headline)
                    .lineLimit(2)
                if !slot.program.infoLine.isEmpty {
                    Text(slot.program.infoLine)
                        .font(.subheadline)
                        .foregroundStyle(.secondary)
                        .lineLimit(1)
                }
                Text(timeLine)
                    .font(.caption)
                    .foregroundStyle(.secondary)
                    .monospacedDigit()
                if showProgress {
                    ProgressView(value: slot.program.progress(at: date))
                        .tint(.accentColor)
                    if let next = slot.channel.next(after: slot.program) {
                        Text("Ensuite \(Fmt.time(next.start)) : \(next.title)")
                            .font(.caption)
                            .foregroundStyle(.secondary)
                            .lineLimit(1)
                    }
                }
            }
            Spacer(minLength: 0)

            if !showProgress, let url = slot.program.imageURL {
                AsyncImage(url: url) { image in
                    image.resizable().scaledToFill()
                } placeholder: {
                    Color.secondary.opacity(0.1)
                }
                .frame(width: 84, height: 56)
                .clipShape(RoundedRectangle(cornerRadius: 8))
            }
        }
        .padding(.vertical, 4)
        .contentShape(Rectangle())
    }

    private var timeLine: String {
        var parts: [String] = []
        if showDay { parts.append(Fmt.day(slot.program.start)) }
        parts.append(slot.program.timeRange)
        parts.append(slot.program.durationText)
        return parts.joined(separator: " · ")
    }
}

struct ChannelLogo: View {
    let channel: Channel
    let size: CGFloat

    var body: some View {
        ZStack {
            RoundedRectangle(cornerRadius: size * 0.22)
                .fill(Color(.secondarySystemBackground))
            if let url = channel.logoURL {
                AsyncImage(url: url) { image in
                    image.resizable().scaledToFit().padding(size * 0.12)
                } placeholder: {
                    initials
                }
            } else {
                initials
            }
        }
        .frame(width: size, height: size)
    }

    private var initials: some View {
        Text(channel.name.prefix(3).uppercased())
            .font(.system(size: size * 0.28, weight: .bold))
            .foregroundStyle(.secondary)
    }
}

struct LiveBadge: View {
    var body: some View {
        Text("EN DIRECT")
            .font(.system(size: 9, weight: .bold))
            .padding(.horizontal, 5)
            .padding(.vertical, 2)
            .background(Color.red, in: Capsule())
            .foregroundStyle(.white)
    }
}
