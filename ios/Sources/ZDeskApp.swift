import SwiftUI
import ReplayKit
import CoreImage
import UIKit

@main struct ZDeskApp: App {
    var body: some Scene { WindowGroup { CompanionView() } }
}

@MainActor struct CompanionView: View {
    @StateObject private var pairing = PhonePairing()
    @State private var code = ""
    @State private var alertsEnabled = false
    @State private var incomingAlert: DashboardTextAlert?
    @State private var showAlert = false
    private var receiveAlerts: Bool { alertsEnabled && pairing.paired && phase == .active }
    @State private var remote = false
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
                Text("IPHONE COMPANION · 1.1").font(.caption).foregroundStyle(.secondary)
                Text("Connect your phone. Stay in control.").font(.title2.bold())
                Text("Server address").font(.headline)
                TextField("HTTPS server address", text: $server)
                    .textFieldStyle(.roundedBorder).keyboardType(.URL)
                    .textInputAutocapitalization(.never).autocorrectionDisabled()
                Text("Pair with ZDesk backup server").font(.headline)
                Text(pairing.message).font(.callout)
                if !pairing.paired {
                    SecureField("Connection passcode", text: $code).textFieldStyle(.roundedBorder)
                    Button("Pair iPhone") {
                        let value = code; code = ""
                        Task { await pairing.pair(value) }
                    }.disabled(pairing.busy || code.isEmpty || recording)
                } else {
                    Button("Forget local pairing", role: .destructive) { pairing.forget() }
                        .disabled(recording)
                }
                Toggle("Receive dashboard alerts while ZDesk is open", isOn: $alertsEnabled)
                    .disabled(!pairing.paired)
                Text("Screen sharing").font(.headline)
                Text("Preview locally, or explicitly share this app with your paired dashboard while it is open. No microphone audio is transmitted. iOS approval is required.")
                if let preview {
                    Image(uiImage: preview).resizable().scaledToFit()
                        .frame(maxHeight: 220).accessibilityLabel("Local screen preview")
                }
                Button("Start local preview") { remote = false; start() }
                    .buttonStyle(.borderedProminent).disabled(recording)
                    .frame(minHeight: 44)
                Button("Start remote view-only sharing") { remote = true; start() }
                    .buttonStyle(.borderedProminent).disabled(recording || !pairing.paired)
                    .frame(minHeight: 44)
                Button("Stop sharing / preview", action: stop)
                    .buttonStyle(.bordered).disabled(!recording).frame(minHeight: 44)
                if !recording { LocalRecording() }
                if let url = URL(string: server), url.scheme == "https", url.host != nil {
                    Link("Open dashboard", destination: url).frame(minHeight: 44)
                }
                Text(status).font(.callout).accessibilityLabel(status)
                Text("Remote viewing is limited to this app while open. Leaving the app or locking the phone stops sharing. Pairing is retained. Remote taps, swipes, wake and background capture are not available.")
                    .font(.footnote).foregroundStyle(.secondary)
            }.padding(20)
        }.background(Color(red: 0.06, green: 0.11, blue: 0.17))
        .preferredColorScheme(.dark)
        .task(id: receiveAlerts) {
            guard receiveAlerts else { return }
            while !Task.isCancelled && receiveAlerts {
                if let item = await pairing.pollAlert(), !Task.isCancelled && receiveAlerts {
                    incomingAlert = item
                    showAlert = true
                }
                try? await Task.sleep(nanoseconds: 3_000_000_000)
            }
        }
        .alert(incomingAlert?.title ?? "ZDesk alert", isPresented: $showAlert) {
            Button("OK", role: .cancel) {}
        } message: {
            Text(incomingAlert?.message ?? "")
        }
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
                let frame = UIImage(cgImage: cg)
                preview = frame
                if remote && phase == .active { Task { if recording && generation == session && remote { await pairing.upload(frame) } } }
            }
        }, completionHandler: { error in
            DispatchQueue.main.async {
                guard generation == session else { return }
                if let error { recording = false; status = error.localizedDescription }
                else { status = remote ? "Remote view-only sharing active" : "Local preview active · nothing transmitted." }
            }
        })
    }
    private func stop() {
        guard recording else { return }
        generation = UUID()
        recording = false
        remote = false
        preview = nil
        status = "Stopped · nothing is shared."
        recorder.stopCapture { _ in }
    }
}
