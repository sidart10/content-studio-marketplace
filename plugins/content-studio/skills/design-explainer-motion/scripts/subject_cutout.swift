// Compatibility launcher. The implementation is owned by tools/motion/explainer.
import Foundation
import Darwin
var root = URL(fileURLWithPath: #filePath).standardizedFileURL.resolvingSymlinksInPath()
for _ in 0..<5 { root.deleteLastPathComponent() }
let source = root.appendingPathComponent("tools/motion/explainer/subject_cutout.swift").path
let command = ["/usr/bin/swift", source] + Array(CommandLine.arguments.dropFirst())
let pointers = command.map { strdup($0) } + [nil]
pointers.withUnsafeBufferPointer { buffer in
    _ = execv(command[0], buffer.baseAddress!)
}
perror("swift compatibility launcher")
exit(127)
