# Access control

| Operation | Administrator | SOC analyst | Viewer |
| --- | --- | --- | --- |
| Dashboard and investigation reads | Yes | Yes | Yes |
| Own password change and logout | Yes | Yes | Yes |
| Alert status and assignment | Yes | Yes | — |
| Rule configuration | Yes | — | — |
| User management and audit | Yes | — | — |

The server checks permission on every protected request. An account requiring a password change can access its profile and change its password or sign out. Assignments accept active administrators or SOC analysts. The account administration transaction serializes updates that could remove the final active administrator.
