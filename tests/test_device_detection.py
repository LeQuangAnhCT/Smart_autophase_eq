import unittest
from smart_autophase.windows.device_detection import best_input, output_candidates, vendor

W='Windows WASAPI'
class DeviceDetectionTests(unittest.TestCase):
    def test_focusrite_over_default_laptop(self):
        laptop=(0,2,0,W,'Microphone Array (Realtek Audio)',True)
        focus=(3,2,0,W,'Analogue 1 + 2 (Focusrite USB Audio)',False)
        self.assertEqual(best_input([laptop,focus]),focus)
        rows=[(5,2,W,'Speakers (Realtek Audio)',True),(6,2,W,'Speakers (Focusrite USB Audio)',False)]
        self.assertEqual(output_candidates(focus,rows)[1],rows[1])
    def test_no_automatic_laptop_or_virtual(self):
        self.assertIsNone(best_input([(0,2,0,W,'Microphone Array (Realtek)',True),(1,2,0,W,'AI Noise-cancelling Input (ASUS Utility)',False)]))
    def test_no_unsafe_output_fallback(self):
        a=(3,2,0,W,'Analogue (Focusrite USB Audio)',False)
        self.assertIsNone(output_candidates(a,[(4,2,W,'Speakers (Realtek)',True)])[1])
        self.assertIsNone(output_candidates(a,[(4,2,W,'Scarlett 2i2 A',False),(5,2,W,'Scarlett 2i2 B',False)])[1])
    def test_wasapi_preferred_and_asio_same_device(self):
        a=(1,2,2,'ASIO','Focusrite USB ASIO',False)
        w=(2,2,0,W,'Analogue (Focusrite USB Audio)',False)
        self.assertEqual(best_input([a,w]),w)
        self.assertEqual(output_candidates(a,[(1,2,'ASIO','Focusrite USB ASIO',False)])[1][0],1)
    def test_known_and_generic_usb(self):
        self.assertEqual(vendor('Scarlett 2i2 USB'),'focusrite')
        self.assertIsNotNone(best_input([(2,2,0,W,'USB Audio CODEC',False)]))
