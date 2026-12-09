import SwiftUI
import WidgetKit

@main
struct ProgrammeTVApp: App {
    @StateObject private var store = EPGStore()
    @Environment(\.scenePhase) private var scenePhase

    var body: some Scene {
        WindowGroup {
            ContentView()
                .environmentObject(store)
                .task { await store.load() }
                .onChange(of: scenePhase) { _, phase in
                    if phase == .active { Task { await store.load() } }
                }
        }
    }
}

@MainActor
final class EPGStore: ObservableObject {
    @Published private(set) var data: EPGData?
    @Published private(set) var isLoading = false
    @Published private(set) var errorMessage: String?

    private var lastFetch: Date?

    init() {
        data = EPGLoader.loadCached()
    }

    var channels: [Channel] { data?.channels ?? [] }

    /// Recharge si les données ont plus de 30 min (ou si force = true).
    func load(force: Bool = false) async {
        if isLoading { return }
        if !force, let last = lastFetch, Date().timeIntervalSince(last) < 30 * 60 { return }
        isLoading = true
        defer { isLoading = false }
        do {
            data = try await EPGLoader.fetch()
            lastFetch = Date()
            errorMessage = nil
            WidgetCenter.shared.reloadAllTimelines()
        } catch {
            errorMessage = data == nil
                ? "Impossible de charger le programme. Vérifie ta connexion."
                : "Pas de connexion : affichage du dernier programme enregistré."
        }
    }

    func nowSlots(at date: Date) -> [Slot] {
        channels.compactMap { ch in ch.current(at: date).map { Slot(channel: ch, program: $0) } }
    }

    func eveningSlots(slot: Int, at date: Date) -> [Slot] {
        guard let data else { return [] }
        return channels.compactMap { ch in data.evening(ch, slot: slot, date: date).map { Slot(channel: ch, program: $0) } }
    }

    func search(_ text: String, from date: Date) -> [Slot] {
        let query = text.trimmingCharacters(in: .whitespaces)
        guard query.count >= 2 else { return [] }
        var result: [Slot] = []
        for ch in channels {
            for p in ch.programs where p.end > date {
                let haystack = [p.title, p.subtitle, p.category, p.category2, p.actors, p.director]
                    .compactMap { $0 }.joined(separator: " ")
                if haystack.range(of: query, options: [.caseInsensitive, .diacriticInsensitive]) != nil {
                    result.append(Slot(channel: ch, program: p))
                }
            }
        }
        return Array(result.sorted { $0.program.s < $1.program.s }.prefix(300))
    }
}
