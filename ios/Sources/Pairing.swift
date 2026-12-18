import SwiftUI
import Security
import UIKit

private struct PairingRecord: Codable {
    let id: String
    let token: String
}
private final class NoRedirect: NSObject, URLSessionTaskDelegate {
    func urlSession(_ session: URLSession, task: URLSessionTask, willPerformHTTPRedirection response: HTTPURLResponse, newRequest request: URLRequest, completionHandler: @escaping (URLRequest?) -> Void) {
        completionHandler(nil)
    }
}
struct DashboardTextAlert: Decodable {
    let title: String
    let message: String
}
@MainActor final class PhonePairing: ObservableObject {
    @Published private(set) var paired = false
    @Published private(set) var busy = false
    @Published private(set) var message = "Not paired"
    private var record: PairingRecord?
    private let base = URL(string: "https://zdesk-backup.onrender.com")!
    private let session = URLSession(configuration: .ephemeral, delegate: NoRedirect(), delegateQueue: nil)
    private let query: [String: Any] = [kSecClass as String: kSecClassGenericPassword, kSecAttrService as String: "com.zdesk.ioscompanion.pairing", kSecAttrAccount as String: "backup"]
    private var sending = false
    private var lastFrame = Date.distantPast
    init() {
        var q = query
        q[kSecReturnData as String] = true
        q[kSecMatchLimit as String] = kSecMatchLimitOne
        var result: CFTypeRef?
        if SecItemCopyMatching(q as CFDictionary, &result) == errSecSuccess,
           let data = result as? Data, let saved = try? JSONDecoder().decode(PairingRecord.self, from: data) {
            record = saved; paired = true; message = "Pairing remembered on this iPhone"
        }
    }
    func pair(_ code: String) async {
        guard !busy, !paired, !code.isEmpty else { return }
        busy = true; defer { busy = false }
        do {
            var req = URLRequest(url: base.appendingPathComponent("api/enroll"))
            req.httpMethod = "POST"; req.timeoutInterval = 30
            req.setValue("application/json", forHTTPHeaderField: "Content-Type")
            req.httpBody = try JSONSerialization.data(withJSONObject: ["code": code, "name": "iPhone"])
            let (data, response) = try await session.data(for: req)
            guard (response as? HTTPURLResponse)?.statusCode == 200 else {
                message = "Pairing rejected or server unavailable"; return
            }
            let saved = try JSONDecoder().decode(PairingRecord.self, from: data)
            guard saved.id.count == 24, saved.id.allSatisfy({ $0.isHexDigit }), !saved.token.isEmpty else { message = "Invalid server response"; return }
            var q = query
            q[kSecValueData as String] = try JSONEncoder().encode(saved)
            q[kSecAttrAccessible as String] = kSecAttrAccessibleWhenUnlockedThisDeviceOnly
            guard SecItemAdd(q as CFDictionary, nil) == errSecSuccess else { message = "Could not save pairing securely"; return }
            record = saved; paired = true; message = "Paired · nothing shared"
        } catch { message = "Could not connect to server" }
    }
    func forget() {
        guard !busy else { return }
        let result = SecItemDelete(query as CFDictionary)
        guard result == errSecSuccess || result == errSecItemNotFound else { message = "Could not remove local pairing"; return }
        record = nil; paired = false; message = "Local pairing removed"
    }
    func pollAlert() async -> DashboardTextAlert? {
        guard let record, UIApplication.shared.applicationState == .active else { return nil }
        var req = URLRequest(url: base.appendingPathComponent("api/devices/\(record.id)/alerts"))
        req.timeoutInterval = 5
        req.setValue("Bearer \(record.token)", forHTTPHeaderField: "Authorization")
        do {
            let (data, response) = try await session.data(for: req)
            guard !Task.isCancelled, UIApplication.shared.applicationState == .active,
                  self.record?.id == record.id, (response as? HTTPURLResponse)?.statusCode == 200 else { return nil }
            return try JSONDecoder().decode(DashboardTextAlert?.self, from: data)
        } catch { return nil }
    }
    func upload(_ image: UIImage) async {
        guard let record, !sending, Date().timeIntervalSince(lastFrame) >= 0.5,
              UIApplication.shared.applicationState == .active,
              let jpeg = image.jpegData(compressionQuality: 0.5) else { return }
        sending = true; lastFrame = Date(); defer { sending = false }
        var req = URLRequest(url: base.appendingPathComponent("api/devices/\(record.id)/frame"))
        req.httpMethod = "POST"; req.timeoutInterval = 5
        req.setValue("Bearer \(record.token)", forHTTPHeaderField: "Authorization")
        req.setValue("image/jpeg", forHTTPHeaderField: "Content-Type")
        req.setValue("ios", forHTTPHeaderField: "X-Companion-Platform")
        req.httpBody = jpeg
        do {
            let (_, response) = try await session.data(for: req)
            if (response as? HTTPURLResponse)?.statusCode != 204 { message = "Frame rejected · check pairing" }
        } catch { message = "Frame delivery interrupted" }
    }
}
