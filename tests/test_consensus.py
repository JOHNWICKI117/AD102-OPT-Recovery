"""Tests for cross-API identity and coverage; no GPU or Windows calls."""
import copy
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
# No build takes place on test import. Keep the tests runnable without the Windows SDK.
if os.name=='nt':
    import consensus as cs

@unittest.skipUnless(os.name=='nt','Windows inventory module')
class Identity(unittest.TestCase):
    def setUp(self):
        self.doc=json.loads((ROOT/'experiments/consensus-v2.json').read_bytes())
        s=self.doc['summary']; self.bdf='0000:01:00.0'  # synthetic test address
        s['graphics']['bdf']=self.bdf
        self.v=copy.deepcopy(s['graphics'])
        self.osvk=dict(self.v,options16='80070057',gpu_upload_heaps=None,d3d_core='system')
        self.api={k:s[k] for k in ['cuda_sm','cuda_cc','cuda_threads_per_sm','cuda_warp','node_mask','nvml_core_count','nvml_core_rc','bar1_bytes']}
        card=dict(pci_device='268910DE',GetBusId=1,GetBusSlotId=0,die='AD102',rev='000000A1',revision='0xa1',
                  subsystem='41621458',info_v2_rc=0,status={k:0 for k in cs.NV_STATUS},rt_cores=66,tensor_cores=264,GetGpuCoreCount=8448,GetShaderSubPipeCount=33)
        smi={'pci/pci_bus_id':'00000000:01:00.0','pci/pci_device_id':card['pci_device'],
             'pci/pci_sub_system_id':card['subsystem'],'vbios_version':s['vbios'],'bar1_memory_usage/total':'16384 MiB'}
        self.before=dict(errors={},windows=dict(nvlddmkm='Running',last_boot='fixed'),driver=s['driver'],nvapi=[card],smi=[smi])
        self.after=copy.deepcopy(self.before)
    def validate(self):
        return cs.check(self.v,self.osvk,self.api,self.before,self.after,self.bdf)
    def test_valid_and_nulls(self):
        self.assertEqual(self.validate(),self.doc['summary'])
        self.assertIsNone(self.validate()['current_masks'])
        self.assertIsNone(self.validate()['os_gpu_upload_heaps'])
        self.assertFalse(self.validate()['graphics']['gpu_upload_heaps'])
        self.assertFalse(self.validate()['confirmed_recovery'])
    def test_repeat(self):
        two=json.loads((ROOT/'experiments/consensus-v2-repeat.json').read_bytes())
        self.assertNotEqual(self.doc['run'],two['run'])
        two['summary']['graphics']['bdf']=self.bdf
        self.assertEqual(self.doc['summary'],two['summary'])
        for doc in (self.doc,two):
            self.assertTrue(doc['uuid_matches_early_smi'] and doc['equal_live_luid'] and doc['equal_live_uuid'])
            self.assertNotIn('local_luid',json.dumps(doc))
    def test_bdf_normalization(self):
        self.assertEqual(cs.normalize('00000000:01:00.0'),self.bdf)
        for invalid in ['00:01:00.0','0000:01:20.0','0000:01:00.8','0000:01:00.0x']:
            with self.assertRaises(ValueError):cs.normalize(invalid)
    def test_disagreements(self):
        for obj,key,wrong in [(self.after,'driver','test'),(self.after['windows'],'last_boot','other'),
                              (self.api,'cuda_sm',68),(self.api,'nvml_core_count',8704),(self.api,'bar1_bytes',2**28),
                              (self.v,'vk_sm_count',68),(self.v,'dxgi_subsys','ffff0000'),(self.v,'d3d_total_lanes',8704),
                              (self.after['smi'][0],'vbios_version','test'),(self.api,'cuda_threads_per_sm',2048)]:
            with self.subTest(key=key):
                old=obj[key];obj[key]=wrong
                with self.assertRaises(ValueError): self.validate()
                obj[key]=old
    def test_luid_and_ambiguity(self):
        key_good='0123456789ABCDEF'
        row=dict(self.v,local_luid=key_good)
        self.assertEqual(cs.match([row],self.bdf,key_good),self.v)
        for rows,key in [([row],'bad'),([row,row],key_good),([],key_good),([dict(row,local_luid='0'*16)],'0'*16)]:
            with self.assertRaises(ValueError): cs.match(rows,self.bdf,key)
    def test_paired_wrong_adapter(self):
        self.osvk['bdf']=self.v['bdf']='0000:02:00.0'
        with self.assertRaises(ValueError): self.validate()
    def test_false_success(self):
        for missing in [None,False,1]:
            for inv in (self.before,self.after):inv['nvapi'][0]['status']['GetShaderSubPipeCount']=missing
            with self.assertRaises(ValueError):self.validate()
        for inv in (self.before,self.after):inv['nvapi'][0]['status']={}
        with self.assertRaises(ValueError):self.validate()
    def test_consistently_wrong_sm(self):
        self.api['cuda_sm']=self.v['vk_sm_count']=self.osvk['vk_sm_count']=68
        with self.assertRaises(ValueError):self.validate()
    def test_linked_nodes(self):
        for key,bad in [('vk_node_mask',0),('vk_node_mask',2),('d3d_node_count',2),('dxgi_matched',False),('d3d_core','unknown')]:
            val=self.v[key];self.v[key]=bad
            with self.assertRaises(ValueError):self.validate()
            self.v[key]=val
    def test_unsupported_not_false(self):
        self.osvk['gpu_upload_heaps']=False
        with self.assertRaises(ValueError): self.validate()
    def test_xml_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/'fake.xml'
            block=b'<gpu id="00000000:01:00.0"><uuid>GPU-' + b'00000000-0000-0000-0000-000000000001</uuid></gpu>'
            f.write_bytes(block.replace(b'01:00',b'02:00')+block)
            self.assertEqual(int.from_bytes(cs.xml_uuid(f,self.bdf),'big'),1)
            f.write_bytes(block*2)
            with self.assertRaises(ValueError): cs.xml_uuid(f,self.bdf)
