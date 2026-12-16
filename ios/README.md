# ZDesk iPhone companion — development preview

This SwiftUI project matches the Android companion's basic setup styling. ReplayKit captures only the app for a local preview after user approval; no network enrollment, screen transmission, microphone, camera, remote commands, or background capture is implemented. Leaving the app stops preview. The dashboard link uses the selected HTTPS address.

Generate the Xcode project with XcodeGen (`xcodegen generate` in this directory). Open ZDesk.xcodeproj on macOS. Select an Apple signing team and a unique bundle identifier for a physical device build. The CI workflow compiles an unsigned device app for validation; it is not an installable IPA. A signed archive and distribution provisioning are required for an installable IPA or TestFlight.
