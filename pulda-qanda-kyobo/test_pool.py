import unittest
from pool import allocate,append_style_pool,Pool
import struct
class AllocatorTest(unittest.TestCase):
 def test_preserves_host_and_avoids_original_module_ids(self):
  host={0x7f140000,0x7f140001,0x7f080000}
  module={0x7f140000,0x7f130002,0x7f080001}
  m=allocate(host,module,{'string':20,'drawable':8},{19:'string',20:'string',8:'drawable'})
  self.assertEqual(set(m),module)
  self.assertFalse(set(m.values())&(host|module))
  self.assertEqual(len(set(m.values())),3)
  self.assertEqual((m[0x7f130002]>>16)&255,20)
 def test_full_high_slot_uses_free_low_slot(self):
  m=allocate({0x7f14ffff},{0x7f130000},{'string':20},{19:'string'})
  self.assertEqual(m[0x7f130000],0x7f140000)
 def test_style_span_remap(self):
  class P:pass
  h=P();h.style_offsets=[];h.styles=b''
  s=P();s.names=['b'];s.style_offsets=[0];s.styles=struct.pack('<IIIIII',0,0,2,0xffffffff,0xffffffff,0xffffffff)
  append_style_pool(h,s,3)
  self.assertEqual(h.style_offsets,[0xffffffff]*3+[0])
  self.assertEqual(struct.unpack_from('<I',h.styles,0)[0],3)
if __name__=='__main__':unittest.main()
