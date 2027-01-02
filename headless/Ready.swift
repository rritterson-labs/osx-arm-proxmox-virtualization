// Inert one-shot response. No arbitrary commands, host credentials or network.
import Foundation
import Darwin

var id = [CChar](repeating: 0, count: 64)
var count = id.count
guard sysctlbyname("kern.bootsessionuuid", &id, &count, nil, 0) == 0,
      let boot = UUID(uuidString: String(cString: id)),
      let line = readLine(), line.utf8.count == 106 else { exit(1) }
let fields = line.split(separator: " ")
guard fields.map({ $0.count }) == [32, 40, 32],
      fields.allSatisfy({ $0.allSatisfy { "0123456789abcdef".contains($0) } }) else { exit(1) }
let total = (1...10000).reduce(0, +)
print("READY \(line) \(boot.uuidString.lowercased()) \(total)")
