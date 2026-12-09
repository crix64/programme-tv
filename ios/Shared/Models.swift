import Foundation

/// Adresse des données publiées par GitHub Actions (à adapter si le dépôt change de nom).
enum Config {
    static let dataURL = URL(string: "https://crix64.github.io/programme-tv/epg.json")!
    static let paris = TimeZone(identifier: "Europe/Paris")!
}

// MARK: - Données

struct EPGData: Codable {
    let generated: Int
    let channels: [Channel]
    /// "2026-12-09" -> id chaîne -> [index ce soir, index 2e partie] (-1 = aucun)
    let evenings: [String: [String: [Int]]]

    var generatedDate: Date { Date(timeIntervalSince1970: TimeInterval(generated)) }

    /// Clé de la soirée affichée : avant 5 h du matin, on reste sur la soirée de la veille.
    static func eveningKey(for date: Date) -> String {
        var cal = Calendar(identifier: .gregorian)
        cal.timeZone = Config.paris
        var day = date
        if cal.component(.hour, from: date) < 5 {
            day = cal.date(byAdding: .day, value: -1, to: date) ?? date
        }
        let c = cal.dateComponents([.year, .month, .day], from: day)
        return String(format: "%04d-%02d-%02d", c.year ?? 0, c.month ?? 0, c.day ?? 0)
    }

    /// slot 0 = ce soir, slot 1 = 2e partie de soirée
    func evening(_ channel: Channel, slot: Int, date: Date = .now) -> TVProgram? {
        guard let idx = evenings[EPGData.eveningKey(for: date)]?[channel.id],
              slot < idx.count, channel.programs.indices.contains(idx[slot]) else { return nil }
        return channel.programs[idx[slot]]
    }
}

struct Channel: Codable, Identifiable, Hashable {
    let id: String
    let name: String
    let logo: String?
    let programs: [TVProgram]

    var logoURL: URL? { logo.flatMap(URL.init(string:)) }

    func current(at date: Date = .now) -> TVProgram? {
        programs.first { $0.start <= date && date < $0.end }
    }

    func next(after program: TVProgram) -> TVProgram? {
        programs.first { $0.s >= program.e }
    }

    static func == (a: Channel, b: Channel) -> Bool { a.id == b.id }
    func hash(into h: inout Hasher) { h.combine(id) }
}

struct TVProgram: Codable, Hashable {
    let s: Int
    let e: Int
    let title: String
    let subtitle: String?
    let desc: String?
    let category: String?
    let category2: String?
    let image: String?
    let episode: String?
    let rating: String?
    let year: String?
    let director: String?
    let actors: String?
    let stars: String?

    enum CodingKeys: String, CodingKey {
        case s, e
        case title = "t", subtitle = "st", desc = "d", category = "c", category2 = "c2"
        case image = "i", episode = "ep", rating = "r", year = "y"
        case director = "dir", actors = "act", stars = "n"
    }

    var start: Date { Date(timeIntervalSince1970: TimeInterval(s)) }
    var end: Date { Date(timeIntervalSince1970: TimeInterval(e)) }
    var imageURL: URL? { image.flatMap(URL.init(string:)) }
    var durationMinutes: Int { max(0, (e - s) / 60) }

    func isLive(at date: Date = .now) -> Bool { start <= date && date < end }

    func progress(at date: Date = .now) -> Double {
        guard e > s else { return 0 }
        return min(1, max(0, (date.timeIntervalSince1970 - Double(s)) / Double(e - s)))
    }

    var timeRange: String { "\(Fmt.time(start)) – \(Fmt.time(end))" }

    var durationText: String {
        let m = durationMinutes
        return m >= 60 ? String(format: "%d h %02d", m / 60, m % 60) : "\(m) min"
    }

    /// Ligne secondaire : catégorie · épisode · sous-titre
    var infoLine: String {
        [category, episode, subtitle].compactMap { $0 }.joined(separator: " · ")
    }
}

/// Un programme avec sa chaîne (listes, recherche, widget).
struct Slot: Identifiable, Hashable {
    let channel: Channel
    let program: TVProgram
    var id: String { "\(channel.id)-\(program.s)" }
}

// MARK: - Formats

enum Fmt {
    private static let timeFormatter: DateFormatter = {
        let f = DateFormatter()
        f.locale = Locale(identifier: "fr_FR")
        f.timeZone = Config.paris
        f.dateFormat = "HH:mm"
        return f
    }()

    private static let dayFormatter: DateFormatter = {
        let f = DateFormatter()
        f.locale = Locale(identifier: "fr_FR")
        f.timeZone = Config.paris
        f.dateFormat = "EEEE d MMMM"
        return f
    }()

    static func time(_ d: Date) -> String { timeFormatter.string(from: d) }

    static func day(_ d: Date) -> String {
        var cal = Calendar(identifier: .gregorian)
        cal.timeZone = Config.paris
        if cal.isDateInToday(d) { return "Aujourd'hui" }
        if cal.isDateInTomorrow(d) { return "Demain" }
        return dayFormatter.string(from: d).capitalized
    }

    static func remaining(_ p: TVProgram, at date: Date = .now) -> String {
        let m = Int(ceil(p.end.timeIntervalSince(date) / 60))
        return m >= 60 ? "encore \(m / 60) h \(String(format: "%02d", m % 60))" : "encore \(max(m, 0)) min"
    }
}

// MARK: - Chargement (app et widget)

enum EPGLoader {
    static var cacheURL: URL {
        FileManager.default.urls(for: .cachesDirectory, in: .userDomainMask)[0]
            .appendingPathComponent("epg.json")
    }

    static func decode(_ data: Data) throws -> EPGData {
        try JSONDecoder().decode(EPGData.self, from: data)
    }

    static func loadCached() -> EPGData? {
        guard let data = try? Data(contentsOf: cacheURL) else { return nil }
        return try? decode(data)
    }

    static func fetch() async throws -> EPGData {
        let request = URLRequest(url: Config.dataURL, cachePolicy: .reloadIgnoringLocalCacheData,
                                 timeoutInterval: 30)
        let (data, response) = try await URLSession.shared.data(for: request)
        guard let http = response as? HTTPURLResponse, http.statusCode == 200 else {
            throw URLError(.badServerResponse)
        }
        let epg = try decode(data)
        try? data.write(to: cacheURL, options: .atomic)
        return epg
    }
}
