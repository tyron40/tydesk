import SwiftUI
import ReplayKit
import CoreImage
import UIKit

@main struct ZDeskApp: App {
    var body: some Scene { WindowGroup { CompanionView() } }
}

struct CompanionView: View {
    @Environment(\.scenePhase) private var phase
    @AppStorage("server") private var server = "https://zdesk-backup.onrender.com"
    @State private var status = "Ready · nothing is shared."
    @State private var recording = false
    @State private var preview: UIImage?
    @State private var generation = UUID()
    private let recorder = RPScreenRecorder.shared()
    private let context = CIContext()
    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 18) {
                Text("ZDesk").font(.largeTitle.bold())
                Text("IPHONE COMPANION · 1.0").font(.caption).foregroundStyle(.secondary)
                Text("Connect your phone. Stay in control.").font(.title2.bold())
                Text("Server address").font(.headline)
                TextField("HTTPS server address", text: $server)
                    .textFieldStyle(.roundedBorder).keyboardType(.URL)
                    .textInputAutocapitalization(.never).autocorrectionDisabled()
                Text("Screen sharing preview").font(.headline)
                Text("This development version previews only this app on your iPhone. No screen, audio or credentials are transmitted. iOS approval is required.")
                if let preview {
                    Image(uiImage: preview).resizable().scaledToFit()
                        .frame(maxHeight: 220).accessibilityLabel("Local screen preview")
                }
                Button("Start local preview", action: start)
                    .buttonStyle(.borderedProminent).disabled(recording)
                    .frame(minHeight: 44)
                Button("Stop preview", action: stop)
                    .buttonStyle(.bordered).disabled(!recording).frame(minHeight: 44)
                if !recording { LocalRecording() }
                if let url = URL(string: server), url.scheme == "https", url.host != nil {
                    Link("Open dashboard", destination: url).frame(minHeight: 44)
                }
                Text(status).font(.callout).accessibilityLabel(status)
                Text("Remote taps, swipes, wake and background capture are not available. Server pairing and remote broadcasting are not included in this preview build.")
                    .font(.footnote).foregroundStyle(.secondary)
            }.padding(20)
        }.background(Color(red: 0.06, green: 0.11, blue: 0.17))
        .preferredColorScheme(.dark)
        .onChange(of: phase) { value in if value == .background { stop() } }
    }
    private func start() {
        guard !recording, recorder.isAvailable else { return }
        let session = UUID()
        generation = session
        recording = true
        status = "Waiting for iOS approval…"
        recorder.isMicrophoneEnabled = false
        recorder.startCapture(handler: { sample, type, error in
            guard error == nil, type == .video,
                  let buffer = CMSampleBufferGetImageBuffer(sample) else { return }
            let source = CIImage(cvPixelBuffer: buffer)
            let scale = min(1, 320 / max(source.extent.width, source.extent.height))
            let image = source.transformed(by: CGAffineTransform(scaleX: scale, y: scale))
            guard let cg = context.createCGImage(image, from: image.extent) else { return }
            DispatchQueue.main.async {
                guard recording, generation == session else { return }
                preview = UIImage(cgImage: cg)
            }
        }, completionHandler: { error in
            DispatchQueue.main.async {
                guard generation == session else { return }
                if let error { recording = false; status = error.localizedDescription }
                else { status = "Local preview active · nothing transmitted." }
            }
        })
    }
    private func stop() {
        guard recording else { return }
        generation = UUID()
        recording = false
        preview = nil
        status = "Stopped · nothing is shared."
        recorder.stopCapture { _ in }
    }
}
