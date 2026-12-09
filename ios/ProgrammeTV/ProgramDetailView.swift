import SwiftUI

struct ProgramDetailView: View {
    let slot: Slot
    @Environment(\.dismiss) private var dismiss

    private var program: TVProgram { slot.program }

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 16) {
                    if let url = program.imageURL {
                        AsyncImage(url: url) { image in
                            image.resizable().scaledToFill()
                        } placeholder: {
                            Rectangle().fill(Color.secondary.opacity(0.1))
                        }
                        .frame(maxWidth: .infinity)
                        .frame(height: 210)
                        .clipped()
                    }

                    VStack(alignment: .leading, spacing: 14) {
                        header
                        chips
                        if program.isLive() { live }
                        if let desc = program.desc {
                            Text(desc)
                                .font(.body)
                                .fixedSize(horizontal: false, vertical: true)
                        }
                        credits
                        nextProgram
                    }
                    .padding(.horizontal)
                }
                .padding(.bottom, 24)
            }
            .ignoresSafeArea(edges: program.imageURL == nil ? [] : .top)
            .toolbar {
                ToolbarItem(placement: .topBarTrailing) {
                    Button { dismiss() } label: {
                        Image(systemName: "xmark.circle.fill")
                            .symbolRenderingMode(.hierarchical)
                            .font(.title2)
                    }
                }
            }
        }
        .presentationDragIndicator(.visible)
    }

    private var header: some View {
        HStack(alignment: .top, spacing: 12) {
            ChannelLogo(channel: slot.channel, size: 48)
            VStack(alignment: .leading, spacing: 4) {
                Text(program.title)
                    .font(.title2.bold())
                if let subtitle = program.subtitle {
                    Text(subtitle)
                        .font(.headline)
                        .foregroundStyle(.secondary)
                }
                Text("\(slot.channel.name) · \(Fmt.day(program.start)) · \(program.timeRange)")
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
                    .monospacedDigit()
            }
        }
    }

    private var chips: some View {
        let optionalItems: [String?] = [program.category, program.category2, program.episode, program.year,
                     program.durationText, program.rating.map { $0.hasPrefix("-") ? "Déconseillé \($0)" : $0 },
                     program.stars.map { "★ \($0)" }]
        let items = optionalItems.compactMap { $0 }
        return ScrollView(.horizontal, showsIndicators: false) {
            HStack(spacing: 8) {
                ForEach(items, id: \.self) { item in
                    Text(item)
                        .font(.caption.weight(.medium))
                        .padding(.horizontal, 10)
                        .padding(.vertical, 5)
                        .background(Color(.secondarySystemBackground), in: Capsule())
                }
            }
        }
    }

    private var live: some View {
        TimelineView(.periodic(from: .now, by: 30)) { context in
            VStack(alignment: .leading, spacing: 4) {
                HStack {
                    LiveBadge()
                    Spacer()
                    Text(Fmt.remaining(program, at: context.date))
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }
                ProgressView(value: program.progress(at: context.date))
            }
        }
    }

    @ViewBuilder
    private var credits: some View {
        if program.director != nil || program.actors != nil {
            VStack(alignment: .leading, spacing: 6) {
                if let director = program.director {
                    LabeledContent("Réalisation", value: director)
                }
                if let actors = program.actors {
                    VStack(alignment: .leading, spacing: 2) {
                        Text("Avec").foregroundStyle(.secondary)
                        Text(actors)
                    }
                }
            }
            .font(.subheadline)
        }
    }

    @ViewBuilder
    private var nextProgram: some View {
        if let next = slot.channel.next(after: program) {
            Divider()
            VStack(alignment: .leading, spacing: 2) {
                Text("Ensuite sur \(slot.channel.name)")
                    .font(.caption)
                    .foregroundStyle(.secondary)
                Text("\(Fmt.time(next.start))  \(next.title)")
                    .font(.subheadline.weight(.semibold))
            }
        }
    }
}
