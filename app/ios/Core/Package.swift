// swift-tools-version:5.9
// The part of the iOS app without any view: what the hub sends and the rules for the lists.
// A package of its own so that `swift test` checks it on the Mac, without a simulator.
import PackageDescription

let package = Package(
    name: "HamBirdCore",
    targets: [
        .target(name: "HamBirdCore"),
        .testTarget(name: "HamBirdCoreTests", dependencies: ["HamBirdCore"]),
    ]
)
