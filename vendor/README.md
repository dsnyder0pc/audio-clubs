# Third-party files

| File | Source | Version | License |
| --- | --- | --- | --- |
| `jsQR-1.4.0.js` | https://github.com/cozmo/jsQR (`dist/jsQR.js` from npm) | 1.4.0 | Apache-2.0 |
| `qrcodejs-1.0.0.min.js` | https://github.com/davidshimjs/qrcodejs (`qrcode.min.js` from cdnjs) | 1.0.0 | MIT |

jsQR reads QR codes from the camera in the SC app's door check-in, on phones whose browser has no built-in QR reader (iPhone Safari among them). It's served from our own server rather than a CDN.

sha256 of `jsQR-1.4.0.js`: `bc40c8a15196236b2314db0856f72ca0b49980cd5413b8c852a7349f5fee0859`

qrcodejs draws QR codes: the club card in the Members app and the sample cards in the SC app. It used to load from cdnjs; it's served from our own server so a CDN problem can't change the code that runs in the apps. The copy matches cdnjs's published integrity hash (`sha512-CNgIRecGo7nphbeZ04Sc13ka07paqdeTu0WR1IM4kNcpmBAUSHSQX0FslNhTDadL4O5SAGapGt4FodqL8My0mA==`) and makes no network requests.

sha256 of `qrcodejs-1.0.0.min.js`: `c541ef06327885a8415bca8df6071e14189b4855336def4f36db54bde8484f36`
