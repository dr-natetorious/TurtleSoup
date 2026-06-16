import { ReactFlowProvider } from '@xyflow/react'
import { ComputeProvider } from './context/ComputeContext'
import { PipelineProvider } from './context/PipelineContext'
import { HeaderBar } from './components/layout/HeaderBar'
import { ExecutionBar } from './components/layout/ExecutionBar'
import { ComputeStrip } from './components/layout/ComputeStrip'
import { KitLibraryPanel } from './components/kit-library/KitLibraryPanel'
import { InspectorPanel } from './components/inspector/InspectorPanel'
import { TurtleCanvas } from './components/canvas/TurtleCanvas'

export function App() {
  return (
    <ReactFlowProvider>
      <ComputeProvider>
        <PipelineProvider>
          <div className="app-shell">
            <HeaderBar />
            <div className="main-layout">
              <KitLibraryPanel />
              <TurtleCanvas />
              <InspectorPanel />
            </div>
            <ExecutionBar />
            <ComputeStrip />
          </div>
        </PipelineProvider>
      </ComputeProvider>
    </ReactFlowProvider>
  )
}
