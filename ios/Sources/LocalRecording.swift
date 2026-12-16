import SwiftUI
import UIKit
import AVFoundation
import UniformTypeIdentifiers

struct LocalRecording: View {
    @Environment(\.scenePhase) private var phase
    @State private var front = false
    @State private var camera = false
    @State private var audio: AVAudioRecorder?
    @State private var pending = false
    @State private var generation = UUID()
    @State private var saved: URL?
    @State private var exporting = false
    @State private var status = "Recordings stay on this device."
    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text("Local recordings").font(.headline)
            Toggle("Use front camera", isOn: $front).disabled(camera)
            Button("Record camera video") {
                let position: UIImagePickerController.CameraDevice = front ? .front : .rear
                guard UIImagePickerController.isSourceTypeAvailable(.camera),
                      UIImagePickerController.isCameraDeviceAvailable(position),
                      UIImagePickerController.availableMediaTypes(for: .camera)?.contains(UTType.movie.identifier) == true else {
                    status = "Selected camera does not support video."; return
                }
                camera = true
            }.disabled(audio != nil || pending).frame(minHeight: 44)
            Button(audio == nil ? "Start sound recording" : "Stop sound recording") {
                if audio == nil { startAudio() } else { stopAudio() }
            }.disabled(pending).frame(minHeight: 44)
            if let saved {
                Text(saved.lastPathComponent).font(.caption)
                Button("Save recording to Files…") { exporting = true }.frame(minHeight: 44)
            }
            Text(status).font(.footnote)
        }
        .sheet(isPresented: $camera) {
            LocalCamera(front: front) { url in
                camera = false
                guard let url else { return }
                do {
                    let dest = try destination(ext: url.pathExtension.isEmpty ? "mov" : url.pathExtension)
                    try FileManager.default.copyItem(at: url, to: dest)
                    saved = dest
                    status = "Video saved locally. Choose a destination in Files."
                } catch { status = error.localizedDescription }
            }
        }
        .sheet(isPresented: $exporting) {
            if let saved { RecordingExport(url: saved) }
        }
        .onDisappear { generation = UUID(); pending = false; stopAudio() }
        .onChange(of: phase) { value in
            if value == .background {
                generation = UUID()
                pending = false
                stopAudio()
            }
        }
    }
    private func destination(ext: String) throws -> URL {
        let root = try FileManager.default.url(for: .documentDirectory, in: .userDomainMask, appropriateFor: nil, create: true)
        return root.appendingPathComponent("ZDesk-" + UUID().uuidString).appendingPathExtension(ext)
    }
    private func startAudio() {
        guard audio == nil, !pending else { return }
        pending = true
        let id = UUID()
        generation = id
        AVAudioSession.sharedInstance().requestRecordPermission { allowed in
            DispatchQueue.main.async {
                guard generation == id else { return }
                pending = false
                guard allowed, phase == .active else { status = "Microphone permission or active app required."; return }
                do {
                    let session = AVAudioSession.sharedInstance()
                    try session.setCategory(.record, mode: .default)
                    try session.setActive(true)
                    let url = try destination(ext: "m4a")
                    let recorder = try AVAudioRecorder(url: url, settings: [
                        AVFormatIDKey: Int(kAudioFormatMPEG4AAC),
                        AVSampleRateKey: 44100,
                        AVNumberOfChannelsKey: 1,
                        AVEncoderAudioQualityKey: AVAudioQuality.high.rawValue
                    ])
                    guard recorder.record() else { throw CocoaError(.fileWriteUnknown) }
                    audio = recorder
                    status = "Recording sound locally · tap Stop to finish."
                } catch {
                    try? AVAudioSession.sharedInstance().setActive(false)
                    status = error.localizedDescription
                }
            }
        }
    }
    private func stopAudio() {
        guard let recorder = audio else { return }
        recorder.stop()
        saved = recorder.url
        audio = nil
        try? AVAudioSession.sharedInstance().setActive(false)
        status = "Sound saved locally. Choose a destination in Files."
    }
}

struct LocalCamera: UIViewControllerRepresentable {
    let front: Bool
    let finish: (URL?) -> Void
    func makeCoordinator() -> Coordinator { Coordinator(finish: finish) }
    func makeUIViewController(context: Context) -> UIImagePickerController {
        let picker = UIImagePickerController()
        picker.sourceType = .camera
        picker.cameraDevice = front ? .front : .rear
        picker.mediaTypes = [UTType.movie.identifier]
        picker.cameraCaptureMode = .video
        picker.videoMaximumDuration = 600
        picker.delegate = context.coordinator
        return picker
    }
    func updateUIViewController(_ controller: UIImagePickerController, context: Context) {}
    final class Coordinator: NSObject, UIImagePickerControllerDelegate, UINavigationControllerDelegate {
        let finish: (URL?) -> Void
        init(finish: @escaping (URL?) -> Void) { self.finish = finish }
        func imagePickerControllerDidCancel(_ picker: UIImagePickerController) { finish(nil) }
        func imagePickerController(_ picker: UIImagePickerController, didFinishPickingMediaWithInfo info: [UIImagePickerController.InfoKey: Any]) {
            finish(info[.mediaURL] as? URL)
        }
    }
}

struct RecordingExport: UIViewControllerRepresentable {
    let url: URL
    func makeUIViewController(context: Context) -> UIDocumentPickerViewController {
        UIDocumentPickerViewController(forExporting: [url], asCopy: true)
    }
    func updateUIViewController(_ controller: UIDocumentPickerViewController, context: Context) {}
}
