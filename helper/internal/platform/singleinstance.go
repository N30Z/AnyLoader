package platform

import (
	"fmt"
	"net"
)

// singleInstancePort is bound purely as a mutex (one below
// config.DefaultPort): successfully binding it means no other Helper
// instance is currently running for this user.
const singleInstancePort = 53210

// AcquireSingleInstanceLock binds a fixed localhost port as a mutex. If
// acquired is false, another instance already holds the lock and release is
// nil. Otherwise release must be called to free the lock on shutdown.
func AcquireSingleInstanceLock() (release func(), acquired bool) {
	ln, err := net.Listen("tcp", fmt.Sprintf("127.0.0.1:%d", singleInstancePort))
	if err != nil {
		return nil, false
	}
	return func() { _ = ln.Close() }, true
}
