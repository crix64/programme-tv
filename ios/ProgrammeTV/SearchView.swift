import SwiftUI

struct SearchView: View {
    @EnvironmentObject private var store: EPGStore
    @State private var query = ""
    @State private var selected: Slot?

    var body: some View {
        NavigationStack {
            let results = store.search(query, from: .now)
            List {
                ForEach(results) { slot in
                    Button { selected = slot } label: {
                        ProgramRow(slot: slot, showDay: true)
                    }
                    .buttonStyle(.plain)
                }
            }
            .listStyle(.plain)
            .overlay {
                if query.trimmingCharacters(in: .whitespaces).count < 2 {
                    ContentUnavailableView("Rechercher", systemImage: "magnifyingglass",
                                           description: Text("Un film, une série, un sport, un acteur…\nSur les 2 prochains jours."))
                } else if results.isEmpty {
                    ContentUnavailableView.search(text: query)
                }
            }
            .navigationTitle("Recherche")
            .searchable(text: $query, placement: .navigationBarDrawer(displayMode: .always),
                        prompt: "Titre, genre, acteur…")
            .autocorrectionDisabled()
            .sheet(item: $selected) { slot in
                ProgramDetailView(slot: slot)
            }
        }
    }
}
